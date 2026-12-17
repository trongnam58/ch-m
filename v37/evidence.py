"""Evidence requests are downstream of proof. The scorer can only order equivalent costs."""

from itertools import product
from math import isfinite

from . import PROTOCOL


def requests(issues, affinity=None):
    spec = PROTOCOL["evidence"]
    options = []
    for issue in sorted(set(issues)):
        if issue == "contact":
            options.append(
                [{"contact_record", "contact_content"}, {"contact_transcript"}]
            )
        elif issue == "contact_content":
            options.append([{"contact_content"}, {"contact_transcript"}])
        else:
            options.append([{issue}])
    sets = (
        {frozenset().union(*plan) for plan in product(*options)} if options else set()
    )
    plans = []
    for p in sets:
        if any(q < p for q in sets):
            continue
        tasks = sorted(p)
        cost = sum(spec["costs"][k] for k in tasks)
        score = sum((affinity or {}).get(k, 0) for k in tasks)
        if not isfinite(score):
            raise ValueError("Invalid affinity")
        plans.append(
            {
                "tasks": tasks,
                "cost": cost,
                "affinity": score,
                "within_budget": cost <= spec["budget"],
            }
        )
    return sorted(plans, key=lambda p: (p["cost"], -p["affinity"], p["tasks"]))
