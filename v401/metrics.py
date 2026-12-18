"""Predeclared denominators. The unit resampled is the entire application."""

from collections import Counter

import numpy as np

from . import CODES, CONFIRM, PLAN

CLAIMS = {"SATISFIED", "VIOLATION"}
ARMS = ("trace", "observed", "strict")
RATIOS = {
    "coverage": ("decisions", "determinate"),
    "inconsistency": ("wrong", "decisions"),
    "risk_changed": ("wrong_changed", "changed_decisions"),
    "risk_trace_changed": ("wrong_trace_changed", "trace_changed_decisions"),
    "silent_miss_rate": ("silent_misses", "negative_reference"),
    "inactive_miss_rate": ("inactive_misses", "negative_reference"),
    "false_alarm_rate": ("false_alarms", "positive_reference"),
}


def counts(truth, output, clean, arm):
    out = Counter()
    for k in CODES:
        y = truth[k]
        p = output[arm][k]
        if y not in CLAIMS:
            out["inactive" if y == "INACTIVE" else "unresolved"] += 1
            out["unscored_claims"] += int(p in CLAIMS)
            continue
        claim = p in CLAIMS
        changed = claim and p != clean[arm][k]
        trace_changed = claim and output["trace"][k] != clean["trace"][k]
        wrong = claim and y != p
        out.update(
            determinate=1,
            decisions=int(claim),
            wrong=int(wrong),
            changed_decisions=int(changed),
            wrong_changed=int(changed and wrong),
            trace_changed_decisions=int(trace_changed),
            wrong_trace_changed=int(trace_changed and wrong),
            withheld=int(not claim),
            lost_activation=int(p == "INACTIVE"),
        )
        if k in CONFIRM:
            continue
        if y == "VIOLATION":
            out.update(
                negative_reference=1,
                silent_misses=int(p == "SATISFIED"),
                inactive_misses=int(p == "INACTIVE"),
                referrals=int(p in ("UNKNOWN", "CONFLICT")),
                detected=int(p == "VIOLATION"),
            )
        else:
            out.update(positive_reference=1, false_alarms=int(p == "VIOLATION"))
    return out


def summary(counter, clean=False):
    result = {
        **dict.fromkeys(
            [
                "inactive",
                "unresolved",
                "unscored_claims",
                "lost_activation",
                "detected",
                "referrals",
                "withheld",
                *(name for pair in RATIOS.values() for name in pair),
            ],
            0,
        ),
        **counter,
    }
    for key, (num, den) in RATIOS.items():
        result[key] = result[num] / result[den] if result[den] else None
    if clean:
        result["implementation_consistency"] = (
            1 - result["inconsistency"] if result["decisions"] else None
        )
    return result


def clustered(groups):
    """Group all repeats for a case before sampling. Same multinomial weights for all arms."""
    ids = sorted(groups)
    if not ids:
        return {"applications": 0, "arms": {}}
    cfg = PLAN["bootstrap"]
    weights = (
        np.random.default_rng(cfg["seed"])
        .multinomial(len(ids), [1 / len(ids)] * len(ids), size=cfg["draws"])
        .astype(float)
    )
    result = {}
    fields = sorted({k for pair in RATIOS.values() for k in pair})
    for arm in ARMS:
        rows = [groups[i][arm] for i in ids]
        total = Counter()
        for row in rows:
            total.update(row)
        samples = weights @ np.array(
            [[x.get(k, 0) for k in fields] for x in rows], dtype=float
        )
        dist = dict(zip(fields, samples.T, strict=True))
        intervals = {}
        for name, (num, den) in RATIOS.items():
            keep = dist[den] > 0
            values = dist[num][keep] / dist[den][keep]
            intervals[name] = {
                "valid_draws": len(values),
                "percentile_95": np.quantile(values, [0.025, 0.975]).tolist()
                if len(values) and len(ids) > 1
                else None,
            }
        result[arm] = {"counts": summary(total), "intervals": intervals}
    return {"applications": len(ids), "arms": result}
