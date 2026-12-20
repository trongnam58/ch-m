"""Dev-only masked link retrieval. No inferred owner is applied to an event."""

from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np

from v5.experiments.ranking import SEEDS, pool, prefix, rate_masks
from v5.graph import CREATE, DEV_SHA, STAGES, Graph, check_link, key
from v5.neural import features
from v40.provenance import trace
from v52 import release
from v54.ranking import BUDGETS, _hits, _quotas

SEED, FOLDS, DRAWS = 5501, 5, 2000
STEPS, LR, L2, HIDDEN = 100, 0.025, 0.001, 12
LEARNED = ("logistic_time", "mlp_time", "logistic", "mlp")
METHODS = ("uniform", "recent", "recent_gap", "symbolic", *LEARNED)
INPUTS = (
    "origin_age",
    "last_age",
    "latest_origin",
    "origin_rank",
    "prior_count",
    "created",
    "sent",
    "returned",
    "cancelled",
    "refused",
    "query_created",
    "query_dispatch",
    "query_accept",
    "query_cancel",
    "predecessor",
)
TIME = (0, 2, 3, 10, 11, 12, 13)


@dataclass(frozen=True)
class Query:
    case: str
    scenario: str
    x: tuple
    target: int


def _split(graphs):
    """Group normalized traces even when application and event IDs differ."""
    aliases = {}
    for g in graphs:
        start = next((e.time for e in g.events if e.time is not None), 0)
        aliases[g.case] = key(
            sorted(
                (e.act, e.life, e.time is None, 0 if e.time is None else e.time - start)
                for e in g.events
            )
        )
    groups = sorted(set(aliases.values()), key=lambda a: key(SEED, a))
    if len(groups) < 2:
        raise ValueError("Need at least two independent multi-offer traces")
    folds = {a: i % FOLDS for i, a in enumerate(groups)}
    return aliases, {c: folds[a] for c, a in aliases.items()}


def _candidates(g, q):
    """Read only the masked graph. The same gate and features serve every arm."""
    if q.owner or g.issue(q):
        raise ValueError("Expected a valid masked event")
    docs, values = features(g, q)
    ids, x = [], []
    for owner, row in zip(docs, values, strict=True):
        if check_link(g, q, owner) is not None:
            continue
        # Prefer a recorded predecessor: created before dispatch, return before
        # acceptance, or dispatch before cancellation. This is a soft cue only.
        predecessor = row[11] and row[5] or row[12] and row[7] or row[13] and row[6]
        ids.append(owner)
        x.append(tuple(row) + (bool(predecessor),))
    return ids, tuple(x)


def _samples(graphs):
    eligible = pool(graphs)
    levels = [("single", None)]
    levels.extend(
        (f"{p}/{seed}", mask)
        for p, seed, mask in rate_masks(graphs)
        if p in (10, 30, 50)
    )
    levels.append(("all", eligible))
    samples = {"prefix": [], "retrospective": []}
    for scenario, mask in levels:
        for g in graphs:
            events = [
                (g.case, e.eid)
                for e in g.events
                if e.act in STAGES and (g.case, e.eid) in eligible
            ]
            targets = [k for k in events if mask is None or k in mask]
            if not targets:
                continue
            for part in [{k} for k in targets] if mask is None else [mask]:
                masked = Graph.build(
                    [
                        dict(e.values, OfferID=None)
                        if (g.case, e.eid) in part
                        else dict(e.values)
                        for e in g.events
                    ],
                    key("v55-mask"),
                )
                for _, eid in sorted(set(targets) & part):
                    q = masked.one(eid)
                    for name, view in (
                        ("prefix", prefix(masked, q)),
                        ("retrospective", masked),
                    ):
                        docs, x = _candidates(view, view.one(eid))
                        truth = g.one(eid).owner
                        target = docs.index(truth) if truth in docs else -1
                        samples[name].append(Query(g.case, scenario, x, target))
    return samples, {
        s: key(sorted(mask)) if mask is not None else None for s, mask in levels
    }


def _fit(train, method, seed):
    """Conditional logit or one-layer MLP with the same listwise loss."""
    cols = TIME if method.endswith("_time") else tuple(range(len(INPUTS)))
    if not train:
        return lambda x: np.zeros(len(x))
    counts = Counter(q.case for q in train)
    weights = np.array([1 / counts[q.case] for q in train]) / len(counts)
    sizes = np.array([len(q.x) for q in train])
    offsets = np.cumsum(sizes) - sizes
    groups = np.repeat(np.arange(len(train)), sizes)
    target = offsets + [q.target for q in train]
    x = np.array([row for q in train for row in q.x], dtype=float)[:, cols]
    nonlinear = method.startswith("mlp")
    if nonlinear:
        rng = np.random.default_rng(seed)
        w = rng.normal(size=(len(cols), HIDDEN)) / np.sqrt(len(cols))
        b = np.zeros(HIDDEN)
        v = rng.normal(size=HIDDEN) / np.sqrt(HIDDEN)
        params = (v, w, b)
    else:
        v = np.zeros(len(cols))
        params = (v,)
    first, second = (
        [np.zeros_like(p) for p in params],
        [np.zeros_like(p) for p in params],
    )
    for step in range(1, STEPS + 1):
        h = np.tanh(x @ w + b) if nonlinear else x
        z = h @ v
        prob = np.exp(z - np.maximum.reduceat(z, offsets)[groups])
        prob /= np.add.reduceat(prob, offsets)[groups]
        prob[target] -= 1
        residual = prob * weights[groups]
        grads = [h.T @ residual + L2 * v]
        if nonlinear:
            dh = residual[:, None] * v * (1 - h**2)
            grads.extend([x.T @ dh + L2 * w, dh.sum(axis=0)])
        for j, (p, grad) in enumerate(zip(params, grads, strict=True)):
            first[j] = 0.9 * first[j] + 0.1 * grad
            second[j] = 0.999 * second[j] + 0.001 * grad**2
            m = first[j] / (1 - 0.9**step)
            s = second[j] / (1 - 0.999**step)
            p -= LR * m / (np.sqrt(s) + 1e-8)

    def predict(rows):
        data = np.asarray(rows, dtype=float)[:, cols]
        return (np.tanh(data @ w + b) if nonlinear else data) @ v

    return predict


def _scores(rows, models):
    x = np.asarray(rows, dtype=float)
    # The heuristic orders by predecessor, last neighbor recency, origin recency.
    order = np.lexsort((x[:, 0], x[:, 1], -x[:, -1]))
    return {
        "uniform": np.zeros(len(x)),
        "recent": -x[:, 0],
        "recent_gap": -x[:, 0],
        "symbolic": -np.argsort(order),
        **{m: np.round(f(rows), 12) for m, f in models.items()},
    }


def _outcome(logits, target, method):
    """Expected top-1, top-2, probes until hit (cap two), scheduling priority."""
    n = len(logits)
    priority = 1 / n
    if method in LEARNED:
        p = np.exp(logits - max(logits))
        priority = round(float(1 / p.sum()), 12)
    elif method == "recent_gap" and n > 1:
        priority = round(float(logits[0] - logits[1]), 12)
    if target < 0:
        return 0.0, 0.0, min(n, 2), priority
    above = int(np.sum(logits > logits[target]))
    tied = int(np.sum(logits == logits[target]))
    one, two = (min(1.0, max(0, k - above) / tied) for k in (1, 2))
    return one, two, 2 - one if n > 1 else 1, priority


def _oof(samples, folds):
    outcomes = np.zeros((len(samples), len(METHODS), 4))
    details = []
    for i in sorted(set(folds.values())):
        train = [
            q for q in samples if folds[q.case] != i and len(q.x) > 1 and q.target >= 0
        ]
        models = {m: _fit(train, m, SEED + i) for m in LEARNED}
        held = [j for j, q in enumerate(samples) if folds[q.case] == i]
        for j in held:
            q = samples[j]
            if not q.x:
                continue
            ranks = _scores(q.x, models)
            outcomes[j] = [_outcome(ranks[m], q.target, m) for m in METHODS]
        details.append(
            {
                "fold": i,
                "train_cases": len({q.case for q in train}),
                "train_queries": len(train),
                "test_queries": len(held),
                "test_cases": len({samples[j].case for j in held}),
                "uniform_fallback": not train,
            }
        )
    return outcomes, details


def _budget(samples, outcomes, folds):
    # Probe the first candidate of a selected ambiguous query once. Quotas are
    # identical across arms. A fold sees only scores made by its own model.
    buckets = defaultdict(lambda: [[] for _ in range(FOLDS)])
    for j, q in enumerate(samples):
        buckets[q.scenario][folds[q.case]].append(j)
    slots = np.zeros(len(BUDGETS), dtype=int)
    hits = np.zeros((len(BUDGETS), len(METHODS)))
    shuffled = np.zeros_like(hits)
    for queues in buckets.values():
        sizes = [len(queue) for queue in queues]
        total = [(sum(sizes) * p + 99) // 100 for p in BUDGETS]
        slots += total
        quotas = np.array([_quotas(sizes, k) for k in total])
        for fold, queue in enumerate(queues):
            if not queue:
                continue
            values = outcomes[queue]
            for j in range(len(METHODS)):
                first = values[:, j, 0]
                hits[:, j] += _hits(values[:, j, 3], first, quotas[:, fold])
                shuffled[:, j] += first.mean() * quotas[:, fold]
    return {
        str(p): {
            "slots": int(slots[i]),
            "methods": {
                m: {
                    "hits": float(hits[i, j]),
                    "random_order_hits": float(shuffled[i, j]),
                }
                for j, m in enumerate(METHODS)
            },
        }
        for i, p in enumerate(BUDGETS)
    }


def _paired(samples, outcomes, aliases):
    """Cluster resampling of fixed OOF predictions. Keep all masks together."""
    groups = sorted({aliases[q.case] for q in samples})
    if len(groups) < 2:
        return None
    index = {a: i for i, a in enumerate(groups)}
    cluster = [index[aliases[q.case]] for q in samples]
    base = np.zeros((len(groups), len(METHODS), 3))
    np.add.at(base, cluster, outcomes[:, :, :3])
    differences = base[:, -1:, :] - base
    size = len(groups)
    draws = np.random.default_rng(SEED).multinomial(size, [1 / size] * size, size=DRAWS)
    n = draws @ np.bincount(cluster)
    estimate = differences.sum(axis=0) / len(samples)
    boots = (draws @ differences.reshape(size, -1)).reshape(DRAWS, len(METHODS), 3)
    low, high = np.quantile(boots / n[:, None, None], [0.025, 0.975], axis=0)
    return {
        m: {
            metric: {
                "delta": float(estimate[j, k]),
                "ci95": [float(low[j, k]), float(high[j, k])],
            }
            for k, metric in enumerate(("top1_rate", "top2_rate", "probes_per_query"))
        }
        for j, m in enumerate(METHODS[:-1])
    }


def _summary(samples, outcomes, aliases):
    n = len(samples)
    methods = {}
    for m, (first, second, probes) in zip(
        METHODS, outcomes.sum(axis=0)[:, :3], strict=True
    ):
        methods[m] = {
            "top1": float(first),
            "top2": float(second),
            "probes": float(probes),
            "recovery": float(first / n) if n else None,
            "top2_recovery": float(second / n) if n else None,
            "probes_per_top2_hit": float(probes / second) if second else None,
        }
    return {
        "queries": n,
        "cases": len({q.case for q in samples}),
        "groups": len({aliases[q.case] for q in samples}),
        "zero": sum(not q.x for q in samples),
        "single": sum(len(q.x) == 1 for q in samples),
        "multiple": sum(len(q.x) > 1 for q in samples),
        "truth_unavailable": sum(q.target < 0 for q in samples),
        "methods": methods,
    }


def _experiment(graphs):
    multi = sorted(
        (g for g in graphs if len(g.members(CREATE)) >= 2), key=lambda g: g.case
    )
    aliases, folds = _split(multi)
    data, masks = _samples(multi)
    results = {}
    for horizon, samples in data.items():
        values, details = _oof(samples, folds)
        indices = [j for j, q in enumerate(samples) if len(q.x) > 1]
        ambiguous = [samples[j] for j in indices]
        scores = values[indices]
        focus = _summary(ambiguous, scores, aliases)
        focus["paired_vs_mlp"] = _paired(ambiguous, scores, aliases)
        focus["budget"] = _budget(ambiguous, scores, folds)
        levels = {}
        for name in ("single", "10", "30", "50", "all"):
            part = [
                j for j, q in enumerate(samples) if q.scenario.split("/")[0] == name
            ]
            sub = [j for j in part if len(samples[j].x) > 1]
            levels[name] = {
                "all": _summary([samples[j] for j in part], values[part], aliases),
                "ambiguous": _summary([samples[j] for j in sub], values[sub], aliases),
            }
        results[horizon] = {
            "all": _summary(samples, values, aliases),
            "ambiguous": focus,
            "levels": levels,
            "folds": details,
        }
    return {
        "protocol": {
            "split": "dev",
            "cases": len(graphs),
            "multi_offer_cases": len(multi),
            "groups": len(set(aliases.values())),
            "seed": SEED,
            "mask_seeds": list(SEEDS),
            "masks_sha256": masks,
            "draws": DRAWS,
            "features": list(INPUTS),
            "time_features": [INPUTS[i] for i in TIME],
            "hidden": HIDDEN,
            "steps": STEPS,
            "learning_rate": LR,
            "l2": L2,
            "primary": "prefix ambiguous, pooled masked queries",
            "training": "case-weighted conditional softmax, separate fit per horizon and fold",
            "scheduling": "learned max softmax, recent_gap age contrast, otherwise 1/n",
            "paired_vs_mlp": "MLP minus comparator per query, bootstrap by trace group",
            "cost": "oracle stop at match or two probes, no real evidence acquired",
            "budget": "one probe per selected ambiguous query, within scenario and fold",
        },
        "folds": {"sha256": key(folds), "count": len(set(folds.values()))},
        "horizons": results,
    }


def evaluate(logs, *, split="dev"):
    """Bind all supplied observations to the trusted dev cohort before masking."""
    if split != "dev":
        raise ValueError("Dev only")
    dev, meta = release.load("dev", False)
    if (
        meta["source"] != DEV_SHA
        or meta["split"] != "dev"
        or logs.keys() != dev.keys()
        or any(trace(logs[c]) != trace(dev[c]) for c in dev)
    ):
        raise ValueError("Expected the complete verified dev cohort")
    return _experiment([Graph.build(dev[c], DEV_SHA) for c in sorted(dev)])
