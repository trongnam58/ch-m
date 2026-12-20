"""Dev-only offline comparison. No queue mutations, exported weights or decisions."""

import json
from collections import defaultdict
from hashlib import sha256

import numpy as np

SEED = 5401
FOLDS = 5
BUDGETS = (10, 20, 30, 50, 100)
HIDDEN, STEPS, LR, L2 = 12, 120, 0.025, 0.001
RULES = tuple(f"R{i:02d}" for i in range(1, 23))
LABELS = {"VIOLATION": 1, "SATISFIED": 0, "UNKNOWN": -1, "INACTIVE": -1}
FEATURES = (
    *RULES,
    "context",
    "trace",
    "other",
    "conflict",
    "trace_flag",
    "log1p_reasons",
    "log1p_tasks",
    "log1p_context_cues",
)


def _features(row):
    """Fixed vocabulary. Only counts from task payloads, never their identifiers."""
    tier, rule = row["tier"], row["rule"]
    if rule not in RULES or tier not in (0, 1, 2):
        raise ValueError("Expected R01-R22 and a valid review tier")
    if row["state"] not in ("UNKNOWN", "CONFLICT"):
        raise ValueError("Expected a pending pair")
    tasks = row["tasks"]
    return (
        *(rule == code for code in RULES),
        *(tier == j for j in range(3)),
        row["state"] == "CONFLICT",
        bool(row["trace_flag"]),
        len(row["reasons"]),
        len(tasks),
        sum(len(t["context"]) for t in tasks),
    )


def _groups(records):
    """Transitive closure of shared cases and normalized trace keys across all views."""
    parent, owners = {}, {}

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for row in records:
        case, alias = row["case_key"], row["alias_key"]
        if not case or not alias:
            raise ValueError("Missing case or trace alias")
        parent.setdefault(case, case)
        a, b = root(case), root(owners.setdefault(alias, case))
        parent[max(a, b)] = min(a, b)
    groups = {k: root(k) for k in sorted(parent)}
    order = sorted(
        set(groups.values()), key=lambda k: sha256(f"{SEED}/{k}".encode()).digest()
    )
    if len(order) < 2:
        raise ValueError("Out-of-fold evaluation needs at least two independent groups")
    assignment = {k: i % FOLDS for i, k in enumerate(order)}
    return {k: assignment[v] for k, v in groups.items()}, len(order)


def _mlp(x, mass, positive, test, seed):
    """Full-batch Adam on weighted binary cross-entropy with L2 on weights."""
    rng = np.random.default_rng(seed)
    w = rng.normal(size=(x.shape[1], HIDDEN)) / np.sqrt(x.shape[1])
    b = np.zeros(HIDDEN)
    v = rng.normal(size=HIDDEN) / np.sqrt(HIDDEN)
    intercept = np.zeros(1)
    params = (w, b, v, intercept)
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    for step in range(1, STEPS + 1):
        h = np.tanh(x @ w + b)
        prob = 1 / (1 + np.exp(-np.clip(h @ v + intercept, -50, 50)))
        residual = (mass * prob - positive) / mass.sum()
        dh = residual[:, None] * v * (1 - h**2)
        gradients = (
            x.T @ dh + L2 * w,
            dh.sum(axis=0),
            h.T @ residual + L2 * v,
            residual.sum(),
        )
        for j, (param, grad) in enumerate(zip(params, gradients)):
            first[j] = 0.9 * first[j] + 0.1 * grad
            second[j] = 0.999 * second[j] + 0.001 * grad**2
            m = first[j] / (1 - 0.9**step)
            s = second[j] / (1 - 0.999**step)
            param -= LR * m / (np.sqrt(s) + 1e-8)
    return np.round(np.tanh(test @ w + b) @ v + intercept, 12)


def _logit(x, mass, positive, test):
    """Weighted logistic regression on the same features and cases as the MLP."""
    x = np.column_stack((x, np.ones(len(x))))
    w = np.zeros(x.shape[1])
    penalty = np.diag([L2] * (len(w) - 1) + [0.0])
    for _ in range(30):
        prob = 1 / (1 + np.exp(-np.clip(x @ w, -50, 50)))
        grad = x.T @ (mass * prob - positive) / mass.sum() + penalty @ w
        curvature = mass * prob * (1 - prob) / mass.sum()
        hessian = (x.T * curvature) @ x + penalty
        step = np.linalg.solve(hessian, grad)
        w -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return np.round(test @ w[:-1] + w[-1], 12)


def _oof(records, assignment, y, *, controls=False):
    # Collapse identical observable inputs. Each training case contributes unit
    # total weight, including all its determinate clean and stress occurrences.
    cases = {case: i for i, case in enumerate(sorted(assignment))}
    cid = np.array([cases[r["case_key"]] for r in records])
    fold = np.array([assignment[k] for k in cases])[cid]
    vocabulary = {}
    keys = [vocabulary.setdefault(key, key) for key in map(_features, records)]
    index = {key: i for i, key in enumerate(sorted(vocabulary))}
    x = np.array(list(index), dtype=float)
    x[:, -3:] = np.log1p(x[:, -3:])
    feature = np.array([index[k] for k in keys])
    scores = np.empty(len(records))
    linear = np.zeros(len(records))
    masked = np.zeros(len(records))
    rule_only = np.zeros(len(records))
    details = []
    for i in sorted(set(assignment.values())):
        test = fold == i
        train = np.flatnonzero(~test & (y >= 0))
        counts = np.bincount(cid[train])
        # Canonical summation order also makes runs invariant to ledger order.
        train = train[np.lexsort((y[train], cid[train], feature[train]))]
        weights = 1.0 / counts[cid[train]]
        mass = np.bincount(feature[train], weights, minlength=len(x))
        positive = np.bincount(feature[train], weights * y[train], minlength=len(x))
        used = mass > 0
        npos = int(y[train].sum())
        fallback = npos in (0, len(train))
        if fallback:
            scores[test] = 0.0  # No supervised contrast. Tie every pending pair.
        else:
            unique, back = np.unique(feature[test], return_inverse=True)
            logits = _mlp(x[used], mass[used], positive[used], x[unique], SEED + i)
            scores[test] = logits[back]
            if controls:
                args = mass[used], positive[used]
                linear[test] = _logit(x[used], *args, x[unique])[back]
                k = len(RULES)
                rule_only[test] = _logit(x[used, :k], *args, x[unique, :k])[back]
                masked[test] = _mlp(x[used, k:], *args, x[unique, k:], SEED + i)[back]
        details.append(
            {
                "fold": i,
                "test_cases": len(set(cid[test])),
                "test_rows": int(test.sum()),
                "train_cases": int(np.count_nonzero(counts)),
                "train_rows": len(train),
                "train_positives": npos,
                "train_distinct_inputs": int(used.sum()),
                "constant_fallback": fallback,
            }
        )
    if controls:
        return fold, scores, details, linear, masked, rule_only
    return fold, scores, details


def _quotas(sizes, k):
    """Proportional integer quotas by largest remainder, then fold number."""
    n = sum(sizes)
    if not n:
        return [0] * len(sizes)
    slots = [k * size // n for size in sizes]
    order = sorted(range(len(sizes)), key=lambda i: -(k * sizes[i] % n))
    for i in order[: k - sum(slots)]:
        slots[i] += 1
    return slots


def _hits(scores, positive, slots):
    """Linear interpolation within a tie gives exact expected hits at the cutoff."""
    _, group, sizes = np.unique(-scores, return_inverse=True, return_counts=True)
    found = np.bincount(group, weights=positive)
    return np.interp(slots, np.r_[0, sizes.cumsum()], np.r_[0, found.cumsum()])


def _metrics(n, positives, slots, baseline, neural, linear, masked, rule_only):
    def summary(hits):
        return {
            "hits": float(hits),
            "recall": float(hits / positives) if positives else None,
            "yield_per_slot": float(hits / slots) if slots else None,
        }

    return {
        "pending": n,
        "positives": positives,
        "slots": slots,
        "context_then_trace": summary(baseline),
        "mlp": summary(neural),
        "logistic": summary(linear),
        "mlp_no_rule": summary(masked),
        "rule_only": summary(rule_only),
        "mlp_minus_logistic": float(neural - linear),
        "delta_hits": float(neural - baseline),
        "delta_recall": float((neural - baseline) / positives) if positives else None,
    }


def _scenario(queues, y, *methods):
    sizes = [len(q) for q in queues]
    n = sum(sizes)
    positives = sum(int((y[q] == 1).sum()) for q in queues)
    budgets = [(n * pct + 99) // 100 for pct in BUDGETS]
    quotas = np.array([_quotas(sizes, k) for k in budgets])
    totals = np.zeros((len(methods), len(BUDGETS)))
    for i, q in enumerate(queues):
        if q:
            for j, scores in enumerate(methods):
                totals[j] += _hits(scores[q], y[q] == 1, quotas[:, i])
    return {
        str(p): _metrics(n, positives, budgets[i], *totals[:, i])
        for i, p in enumerate(BUDGETS)
    }


def _pooled(stress):
    pooled = {}
    for pct in BUDGETS:
        rows = [item[str(pct)] for item in stress]
        pooled[str(pct)] = _metrics(
            sum(r["pending"] for r in rows),
            sum(r["positives"] for r in rows),
            sum(r["slots"] for r in rows),
            sum(r["context_then_trace"]["hits"] for r in rows),
            sum(r["mlp"]["hits"] for r in rows),
            sum(r["logistic"]["hits"] for r in rows),
            sum(r["mlp_no_rule"]["hits"] for r in rows),
            sum(r["rule_only"]["hits"] for r in rows),
        )
    return pooled


def evaluate(records, *, split="dev", scenarios=None):
    """Rank only within scenario and OOF fold. Inputs must come from verified dev."""
    if split != "dev":
        raise ValueError("Dev only")
    records = list(records)
    if any(r.get("split", "dev") != "dev" for r in records):
        raise ValueError("Dev only")
    assignment, groups = _groups(records)
    y = np.array([LABELS[r["truth"]] for r in records])
    fold, scores, details, linear, masked, rule_only = _oof(
        records, assignment, y, controls=True
    )
    baseline = np.array([-r["tier"] for r in records])
    queues = defaultdict(lambda: [[] for _ in details])
    for i, row in enumerate(records):
        queues[row["scenario"]][fold[i]].append(i)
    results = {
        name: _scenario(queues[name], y, baseline, scores, linear, masked, rule_only)
        for name in sorted(set(queues).union(scenarios or ()))
    }
    stress = [item for name, item in results.items() if name != "clean"]
    return {
        "protocol": {
            "split": split,
            "seed": SEED,
            "cases": len(assignment),
            "groups": groups,
            "folds": len(details),
            "fold_sha256": sha256(
                json.dumps(assignment, sort_keys=True).encode()
            ).hexdigest(),
            "features": list(FEATURES),
            "grouping": "original case and normalized clean trace aliases",
            "exploratory_controls": ["logistic", "mlp_no_rule", "rule_only"],
            "target": "VIOLATION vs SATISFIED with all pending pairs consuming budget",
            "model": "tanh hidden layer, logit, case-weighted BCE, Adam",
            "hidden": HIDDEN,
            "steps": STEPS,
            "learning_rate": LR,
            "l2": L2,
            "ranking": "within scenario and fold only, uniform expected ties",
            "budget": "ceil per scenario, proportional largest remainder across folds",
            "stress_scenarios": len(stress),
            "stress_pooling": "sum counts across repeated affected occurrences",
        },
        "folds": details,
        "clean": results.get("clean"),
        "stress": _pooled(stress),
        "scenarios": results,
    }
