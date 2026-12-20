"""Budget is measured in pairs, not reviewer time. Every deferred item stays visible."""

import numpy as np

METHODS = (
    "shuffle",
    "trace_first",
    "missing_first",
    "context_first",
    "context_then_trace",
)
BUDGET = (10, 20, 30, 50, 100)


def strata(cache, scenarios, labels, negative):
    """Create disjoint tiers without consulting labels to assign order."""
    case_ids = sorted(labels)
    if next(iter(scenarios), None) != "clean":
        raise ValueError("Clean scenario must come first")
    slots = {c: i for i, c in enumerate(case_ids)}
    counts = np.zeros(
        (len(case_ids), len(scenarios), len(METHODS), 3, 2), dtype=np.int32
    )
    for j, chosen in enumerate(scenarios.values()):
        for cid, uid in chosen.items():
            states, work, baseline = cache[uid]
            for k, state in states.items():
                if state not in {"UNKNOWN", "CONFLICT"}:
                    continue
                levels = (
                    0,
                    int(k not in baseline),
                    int(k not in work),
                    2 if k not in work else int(not work[k]["priority"]),
                    0
                    if k in work and work[k]["priority"]
                    else (1 if k in baseline else 2),
                )
                for arm, lvl in enumerate(levels):
                    row = counts[slots[cid], j, arm, lvl]
                    row[0] += 1
                    row[1] += labels[cid][k] == negative
    return counts


def yield_at(grouped, pct):
    """Expected hits with uniform tie-breaking inside each tier per scenario."""
    n, hits = grouped[..., 0], grouped[..., 1]
    allowed = (n.sum(axis=-1) * pct + 99) // 100
    available = allowed[..., None] - np.cumsum(n, axis=-1) + n
    visits = np.minimum(np.maximum(0, available), n)
    found = (visits * hits / np.maximum(1, n)).sum(axis=(-1, -3))
    return allowed.sum(axis=-2), found


def budgets(counts, draws=2000, seed=5401):
    """Draw the same original cases across all scenarios and methods."""
    cases = len(counts)
    weights = np.random.default_rng(seed).multinomial(
        cases, [1 / cases] * cases, size=draws
    )
    rows = []
    for split, data in (("clean", counts[:, :1]), ("stress", counts[:, 1:])):
        # Recompute quotas separately per scenario in each resampled cohort.
        total = data.sum(axis=0, dtype=np.int64)
        deltas = {pct: [] for pct in BUDGET}
        flat = data.reshape(cases, -1).astype(np.float64)
        for start in range(0, draws, 64):
            replicas = (
                (weights[start : start + 64] @ flat)
                .astype(np.int64)
                .reshape((-1, *total.shape))
            )
            for pct in BUDGET:
                _, found = yield_at(replicas, pct)
                deltas[pct].append(found[..., [-1]] - found)
        for pct in BUDGET:
            visits, hits = yield_at(total, pct)
            if not np.all(visits == visits[0]):
                raise ValueError("Unequal review budgets")
            low, high = np.quantile(np.concatenate(deltas[pct]), [0.025, 0.975], axis=0)
            for j, method in enumerate(METHODS):
                rows.append(
                    {
                        "scope": split,
                        "percent": pct,
                        "method": method,
                        "reviewed_pairs": int(visits[j]),
                        "expected_V": round(float(hits[j]), 3),
                        "hybrid_minus_method": round(float(hits[-1] - hits[j]), 3),
                        "low": round(float(low[j]), 3),
                        "high": round(float(high[j]), 3),
                    }
                )
    return rows
