"""Causal offer retrieval with an event-to-offer GNN and held-apart calibration.

Only the training loss sees an optional soft penalty. No graph link or verdict
is ever changed by this module. Confidence concerns first-document retrieval
within the supplied candidate set, never legal compliance.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from math import log1p

import numpy as np
from scipy.sparse import csr_matrix

from src.loan_v3.common import key
from v38 import PLAN as BASELINE
from v38 import faults, metrics
from v38 import model as m
from v39 import learning as prior

METHODS = ("chronology", "heuristic", "linear", "mlp", "gnn", "gnn_symbolic")
SCOPES = ("all", "single", "multi", "beyond_budget")
SEED = 4007
HIDDEN = 8
STEPS = 80
RATE = 0.028
L2 = 0.005
PENALTY = 0.25
RISK_TARGET = 0.10
MIN_GROUPS = 3
TEMPERATURES = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0)
THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99)
CHANNELS = (m.CREATED, m.SENT, m.ONLINE, "O_Returned", m.CANCEL, "O_Refused")
group_key = prior.group_key


@dataclass(frozen=True)
class Graph:
    docs: list
    x: list
    priorities: list
    edges: list
    terminal: list


def _graph(events, q):
    # Reuse the exact v3.9 node set and score comparators. GNN messages
    # are separately derived from individual earlier event-to-offer edges.
    docs, x, priorities = prior._features(events, q)
    if not docs:
        return Graph([], [], [], [], [])
    source = {}
    conflict = set()
    for e in events:
        if e.time is None or e.time >= q.time or not e.eid:
            continue
        tag = (e.time, e.act, e.life, e.offer)
        if source.setdefault(e.eid, tag) != tag:
            conflict.add(e.eid)
    index = {eid: j for j, eid in enumerate(docs)}
    edges = []
    terminal = [False] * len(docs)
    for eid, (t, act, life, owner) in source.items():
        if (
            eid in conflict
            or life != "complete"
            or owner not in index
            or act not in CHANNELS
            or t <= source[owner][0]
        ):
            continue
        j = index[owner]
        terminal[j] |= act in (m.CANCEL, "O_Refused")
        edges.append(
            (
                j,
                (
                    *(act == a for a in CHANNELS),
                    log1p((q.time - t) / 1e9) / 16,
                    log1p((t - source[owner][0]) / 1e9) / 16,
                    1.0,
                ),
            )
        )
    priorities = [(*p[:-2], p[-2] - q.time, p[-1] - q.time) for p in priorities]
    return Graph(docs, x, priorities, sorted(edges), terminal)


@dataclass(frozen=True)
class Batch:
    event: np.ndarray
    offer: np.ndarray
    event_to_offer: csr_matrix
    older: csr_matrix
    cost: np.ndarray
    sizes: np.ndarray
    starts: np.ndarray
    targets: np.ndarray


def _batch(examples):
    """Disjoint union of prefix graphs, keeping offer adjacency within a query."""
    sizes = np.array([len(g.docs) for g, _ in examples], dtype=int)
    starts = sizes.cumsum() - sizes
    n = int(sizes.sum())
    features = []
    edges = []
    receivers = []
    older = []
    cost = []
    for base, (g, _) in zip(starts, examples, strict=True):
        # Query type is broadcast to all candidate nodes. No outcome fields.
        features.extend((x[0], x[2], x[3], *x[-4:], 1.0) for x in g.x)
        for j, values in g.edges:
            receivers.append(base + j)
            edges.append(values)
        older.extend(range(base, base + len(g.docs) - 1))
        cost.extend(g.terminal)
    # Each event sends a trainable message to its observed offer. A second
    # round passes offer states along the chronological creation chain.
    n_edges = len(edges)
    receivers = np.asarray(receivers, dtype=int)
    weights = 1 / np.sqrt(np.bincount(receivers, minlength=n)[receivers])
    adjacency = csr_matrix(
        (weights, (receivers, np.arange(n_edges))), shape=(n, n_edges)
    )
    older = np.array(older, dtype=int)
    next_offer = csr_matrix((np.ones(len(older)), (older, older + 1)), shape=(n, n))
    return Batch(
        np.asarray(edges, dtype=float).reshape(n_edges, len(CHANNELS) + 3),
        np.asarray(features, dtype=float),
        adjacency,
        next_offer,
        np.asarray(cost, dtype=float),
        sizes,
        starts,
        starts + [y for _, y in examples],
    )


def _initialize():
    rng = np.random.default_rng(SEED)
    return [
        rng.normal(0, 1 / np.sqrt(n), shape)
        for n, shape in (
            (9, (9, HIDDEN)),
            (HIDDEN + 8, (HIDDEN + 8, HIDDEN)),
            (3 * HIDDEN + 5, (3 * HIDDEN + 5, HIDDEN)),
            (HIDDEN, (HIDDEN,)),
        )
    ]


def _forward(b, params):
    event, offer, link, output = params
    h = np.tanh(b.event @ event)
    received = np.column_stack((b.offer, b.event_to_offer @ h))
    o = np.tanh(received @ offer)
    context = np.column_stack((o, b.older @ o, b.older.T @ o, b.offer[:, -5:]))
    z = np.tanh(context @ link)
    return z @ output, (h, received, o, context, z)


def _objective(b, params, penalty):
    """Mean listwise NLL plus penalty * expected prior-terminal mass, plus L2."""
    logits, (h, received, o, ctx, z) = _forward(b, params)
    logits -= np.repeat(np.maximum.reduceat(logits, b.starts), b.sizes)
    ex = np.exp(logits)
    totals = np.add.reduceat(ex, b.starts)
    p = ex / np.repeat(totals, b.sizes)
    mass = np.add.reduceat(p * b.cost, b.starts)
    loss = (np.log(totals) - logits[b.targets] + penalty * mass).mean()
    loss += 0.5 * L2 * sum((w * w).sum() for w in params)
    # d E[c]/d logit_i = p_i (c_i - E[c]). No hard exclusions.
    d = p * (1 + penalty * (b.cost - np.repeat(mass, b.sizes)))
    d[b.targets] -= 1
    d /= len(b.starts)
    dz = d[:, None] * params[3] * (1 - z * z)
    self_, older, newer = np.split((dz @ params[2].T)[:, : 3 * HIDDEN], 3, axis=1)
    do = (self_ + b.older.T @ older + b.older @ newer) * (1 - o * o)
    dh = (b.event_to_offer.T @ (do @ params[1].T)[:, -HIDDEN:]) * (1 - h * h)
    grads = [b.event.T @ dh, received.T @ do, ctx.T @ dz, z.T @ d]
    return loss, [g + L2 * w for g, w in zip(grads, params, strict=True)]


def _train(b, penalty):
    # Both GNNs start with exactly the same weights and see the same examples.
    params = _initialize()
    momentum = [np.zeros_like(p) for p in params]
    variance = [np.zeros_like(p) for p in params]
    for t in range(1, STEPS + 1):
        _, grads = _objective(b, params, penalty)
        for w, g, u, v in zip(params, grads, momentum, variance, strict=True):
            u[:] = 0.9 * u + 0.1 * g
            v[:] = 0.999 * v + 0.001 * g * g
            w -= RATE * (u / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    for p in params:
        if not np.isfinite(p).all():
            raise ArithmeticError("Non-finite GNN weight")
        p.setflags(write=False)
    return params


def _scores(g, baseline, networks):
    n = len(g.docs)
    chronology = -np.arange(n, dtype=float)
    result = {name: chronology for name in METHODS}
    if n < 2:
        return result
    order = sorted(range(n), key=g.priorities.__getitem__, reverse=True)
    result["heuristic"] = -np.argsort(order).astype(float)
    if networks:
        x = np.asarray(g.x, dtype=float)
        result["linear"] = np.einsum(
            "ni,i->n", prior._linear_matrix(x), baseline.linear
        )
        result["mlp"] = prior._forward(
            x, baseline.hidden, baseline.bias, baseline.output
        )[0]
        b = _batch([(g, 0)])
        for name, params in networks.items():
            result[name] = _forward(b, params)[0]
    return result


def _prob(scores, t):
    exp = np.exp((scores - scores.max()) / t)
    return exp / exp.sum()


def _visible(rows, q):
    hidden = replace(q, offer=None)
    return _graph(
        tuple(e for e in rows if e.time is not None and e.time < q.time), hidden
    )


def _examples(logs, calibration=False):
    # Each observed child becomes one query. Calibration additionally hides
    # 20% of sibling links under a fixed, independent MCAR mask.
    masked = {}
    if calibration:
        masked = next(
            chosen
            for label, chosen, _, _ in faults.scenarios(logs, [SEED])
            if label == f"E03/MCAR/20/{SEED}"
        )
    for cid in sorted(logs):
        rows = logs[cid]
        group = group_key(rows)
        view = faults.apply(rows, "E03", masked.get(cid, set()))
        for q in sorted(rows, key=m.chronological):
            if q.time is None or not q.offer or q.act not in prior.STAGES:
                continue
            g = _visible(view, q)
            if len(g.docs) > 1 and q.offer in g.docs:
                yield group, g, g.docs.index(q.offer)


def _calibrate(records):
    """Empirical grouped selection only, no confidence guarantee after tuning."""

    def average(groups):
        return float(np.mean([np.mean(items) for items in groups.values()]))

    def nll(t):
        groups = defaultdict(list)
        for group, logits, y in records:
            groups[group].append(-np.log(max(1e-15, _prob(logits, t)[y])))
        return average(groups)

    temp = min(TEMPERATURES, key=lambda t: (nll(t), abs(t - 1.0))) if records else 1.0
    summary = {
        "temperature": temp,
        "threshold": None,
        "groups": len({g for g, _, _ in records}),
        "queries": len(records),
        "selected_groups": 0,
        "selected_queries": 0,
        "risk": None,
    }
    ranked = [(g, _prob(s, temp).max(), int(s.argmax() != y)) for g, s, y in records]
    for threshold in THRESHOLDS:
        selected = defaultdict(list)
        for g, confidence, error in ranked:
            if confidence >= threshold:
                selected[g].append(error)
        if len(selected) >= MIN_GROUPS and average(selected) <= RISK_TARGET:
            summary.update(
                threshold=threshold,
                selected_groups=len(selected),
                selected_queries=sum(map(len, selected.values())),
                risk=average(selected),
            )
            break
    return summary


@dataclass(frozen=True)
class Model:
    baseline: prior.Model
    networks: dict
    calibration: dict
    audit: dict


def _fit(train, cal):
    baseline = prior.fit(train)
    examples = [(g, y) for _, g, y in _examples(train)]
    if len(examples) != baseline.training_queries:
        raise ValueError("Inconsistent training query inventory")
    nets = {}
    if examples:
        b = _batch(examples)
        nets = {"gnn": _train(b, 0.0), "gnn_symbolic": _train(b, PENALTY)}
    records = defaultdict(list)
    for group, g, y in _examples(cal, True):
        for k, s in _scores(g, baseline, nets).items():
            if nets or k in METHODS[:2]:
                records[k].append((group, s, y))
    calibration = {k: _calibrate(records[k]) for k in METHODS}
    audit = {
        "training_queries": len(examples),
        "training_applications": len(train),
        "calibration_applications": len(cal),
        "train_digest": key(sorted(train)),
        "calibration_digest": key(sorted(cal)),
        "fallback": not nets,
        "calibration": calibration,
        "queries_with_prior_terminal": sum(any(g.terminal) for g, _ in examples),
        "true_target_with_prior_terminal": sum(g.terminal[y] for g, y in examples),
    }
    return Model(baseline, nets, calibration, audit)


def _splits(dev_logs, eval_logs, same_split):
    if not eval_logs:
        raise ValueError("Missing evaluation cases")
    shapes = {cid: group_key(rows) for cid, rows in dev_logs.items()}
    targets = {cid: group_key(rows) for cid, rows in eval_logs.items()}
    if same_split:
        if shapes != targets:
            raise ValueError("OOF requires matching development and evaluation cases")
    elif set(shapes) & set(targets) or set(shapes.values()) & set(targets.values()):
        raise ValueError("Development/evaluation overlap including aliases")
    # Same outer folds as v3.9. The next fold calibrates each OOF model.
    groups = {cid: int(s[:16], 16) % prior.FOLDS for cid, s in shapes.items()}
    for fold in sorted(set(groups.values())) if same_split else (None,):
        cal_fold = (fold + 1) % prior.FOLDS if same_split else 0
        train = {
            cid: rows
            for cid, rows in dev_logs.items()
            if groups[cid] not in (fold, cal_fold)
        }
        cal = {cid: rows for cid, rows in dev_logs.items() if groups[cid] == cal_fold}
        held = (
            {cid for cid, f in groups.items() if f == fold}
            if same_split
            else set(eval_logs)
        )
        yield fold, held, _fit(train, cal)


def models_for(dev_logs, eval_logs, same_split):
    return {
        cid: model
        for _, ids, model in _splits(dev_logs, eval_logs, same_split)
        for cid in ids
    }


def _predict(scores, cal):
    if not len(scores):
        return [], False, 0.0, 0.0
    order = np.argsort(-scores, kind="stable").tolist()
    threshold = cal["threshold"]
    confidence = float(_prob(scores, cal["temperature"])[order[0]])
    accepted = threshold is not None and confidence >= threshold
    return order, accepted, float(_prob(scores, 1.0)[order[0]]), confidence


def rank(events, model):
    """At most two unverified suggestions. Empty means manual lookup."""
    out = {}
    for q in events:
        if q.offer or q.act not in prior.STAGES:
            continue
        if q.pos in out:
            raise ValueError("Duplicate query row")
        g = _graph(events, q)
        scores = _scores(g, model.baseline, model.networks)["gnn_symbolic"]
        order, accepted, _, _ = _predict(scores, model.calibration["gnn_symbolic"])
        out[q.pos] = [g.docs[i] for i in order[: prior.BUDGET]] if accepted else []
    return out


@dataclass(frozen=True)
class Retrieval:
    cid: str
    seed: str
    count: int
    first: bool
    recovered: bool
    opened: int
    accepted: bool
    raw: float
    confidence: float
    outside: bool


def _errors(rows, attr):
    if not rows:
        return None, None
    bins = defaultdict(list)
    sq = 0.0
    for r in rows:
        p = getattr(r, attr)
        error = p - int(r.first)
        sq += error * error
        bins[min(int(5 * p), 4)].append(error)
    return sq / len(rows), sum(abs(sum(items)) for items in bins.values()) / len(rows)


def _summary(rows):
    n = len(rows)
    available = [r for r in rows if r.count]
    selected = [r for r in rows if r.accepted]
    by_case = defaultdict(list)
    for r in selected:
        by_case[r.cid].append(int(not r.first))
    first = sum(r.first for r in rows)
    recovered = sum(r.recovered for r in rows)
    opens = sum(r.opened for r in rows)
    chosen_opens = sum(r.opened for r in selected)
    chosen_recovered = sum(r.recovered for r in selected)
    errors = sum(not r.first for r in selected)
    brier, ece = _errors(available, "confidence")
    raw_brier, raw_ece = _errors(available, "raw")
    return {
        "requests": n,
        "applications": len({r.cid for r in rows}),
        "first": first,
        "recovered": recovered,
        "opened": opens,
        "no_candidates": n - len(available),
        "target_outside_candidates": sum(r.outside for r in rows),
        "recall_at_1": metrics.ratio(first, n),
        "recall_at_2": metrics.ratio(recovered, n),
        "opens_per_request": metrics.ratio(opens, n),
        "opens_per_recovery": metrics.ratio(opens, recovered),
        "accepted": len(selected),
        "abstained": n - len(selected),
        "accepted_errors": errors,
        "accepted_applications": len(by_case),
        "coverage": metrics.ratio(len(selected), n),
        "risk": metrics.ratio(errors, len(selected)),
        "application_risk": float(np.mean([np.mean(v) for v in by_case.values()]))
        if by_case
        else None,
        "accepted_recovered": chosen_recovered,
        "accepted_opened": chosen_opens,
        "accepted_recall_at_2": metrics.ratio(chosen_recovered, len(selected)),
        "assisted_per_request": metrics.ratio(chosen_recovered, n),
        "brier": brier,
        "ece": ece,
        "raw_brier": raw_brier,
        "raw_ece": raw_ece,
    }


def _paired(rows):
    # Equal case weights after averaging represented seeds. Confidence
    # intervals condition on the fitted models and calibration split.
    parts = defaultdict(lambda: defaultdict(list))
    for method, values in rows.items():
        for r in values:
            parts[r.cid, r.seed][method].append(r)
    cases = defaultdict(list)
    for (cid, _), part in sorted(parts.items()):
        cases[cid].append({k: _summary(v) for k, v in part.items()})
    out = {}
    for k in METHODS[:-1]:
        measures = {}
        for metric in (
            "recall_at_1",
            "recall_at_2",
            "coverage",
            "assisted_per_request",
        ):
            delta = {
                cid: [v["gnn_symbolic"][metric] - v[k][metric] for v in data]
                for cid, data in cases.items()
            }
            s = metrics.paired([], delta)["secondary"]
            measures[metric] = {
                "applications": s["n"],
                "difference": s["B7_minus_B6_recovery"],
                "paired_bootstrap_95": s["paired_bootstrap_95"],
            }
        out["gnn_symbolic_minus_" + k] = measures
    return out


def evaluate(dev_logs, eval_logs, same_split):
    models = {}
    audit = []
    for fold, ids, model in _splits(dev_logs, eval_logs, same_split):
        models.update(dict.fromkeys(ids, model))
        audit.append(
            dict(
                model.audit,
                fold=fold,
                evaluation_applications=len(ids),
                evaluation_digest=key(sorted(ids)),
            )
        )
    buckets = {scope: {k: [] for k in METHODS} for scope in SCOPES}
    for label, selected, _, _ in faults.scenarios(eval_logs):
        if not label.startswith("E03/MCAR/20/"):
            continue
        seed = label.split("/")[-1]
        for cid, positions in selected.items():
            model = models[cid]
            source = eval_logs[cid]
            view = faults.apply(source, "E03", positions)
            answers = {e.pos: e.offer for e in source if e.pos in positions}
            if len(answers) != len(positions):
                raise ValueError("Invalid query positions")
            for q in sorted(view, key=m.chronological):
                if q.pos not in positions:
                    continue
                g = _graph(view, q)
                scores = _scores(g, model.baseline, model.networks)
                for name, s in scores.items():
                    order, accepted, raw, confidence = _predict(
                        s, model.calibration[name]
                    )
                    docs = [g.docs[i] for i in order[: prior.BUDGET]]
                    truth = answers[q.pos]
                    hit = truth in docs
                    row = Retrieval(
                        cid,
                        seed,
                        len(g.docs),
                        bool(docs) and docs[0] == truth,
                        hit,
                        docs.index(truth) + 1 if hit else len(docs),
                        accepted,
                        raw,
                        confidence,
                        truth not in g.docs,
                    )
                    buckets["all"][name].append(row)
                    if row.count == 1:
                        buckets["single"][name].append(row)
                    if row.count > 1:
                        buckets["multi"][name].append(row)
                    if row.count > prior.BUDGET:
                        buckets["beyond_budget"][name].append(row)

    def stats(seed=None):
        return {
            scope: {
                k: _summary([v for v in values if seed is None or v.seed == seed])
                for k, values in methods.items()
            }
            for scope, methods in buckets.items()
        }

    return {
        "settings": {
            "task": "E03/MCAR/20",
            "seeds": BASELINE["seeds"],
            "budget": prior.BUDGET,
            "training": "grouped_oof" if same_split else "dev_only",
            "weight_seed": SEED,
            "hidden": HIDDEN,
            "steps": STEPS,
            "rate": RATE,
            "l2": L2,
            "terminal_penalty": PENALTY,
            "empirical_risk_target": RISK_TARGET,
            "minimum_calibration_groups": MIN_GROUPS,
            "threshold_grid": list(THRESHOLDS),
            "temperature_grid": list(TEMPERATURES),
            "advisory_only": True,
            "statistical_guarantee": False,
            "confidence_scope": "Top-1 among observed candidates. Singleton confidence 1 is conditional, not identity evidence.",
            "ece_bins": 5,
            "calibration_design": "Multi-candidate queries, focal edge and MCAR 20% sibling mask hidden, equal group weights",
        },
        "models": audit,
        **stats(),
        "by_seed": {str(seed): stats(str(seed)) for seed in BASELINE["seeds"]},
        "paired": {s: _paired(buckets[s]) for s in SCOPES},
    }
