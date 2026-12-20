"""Bundle visible evidence requests within cases. No answers enter scheduling."""

from collections import defaultdict
from fractions import Fraction

from v5.graph import key

COST = {"certify": 2, "verify": 2, "supplement": 3, "reconcile": 5, "review": 4}
ORDER = ("reconcile", "review", "supplement", "verify", "certify")


def schedule(rows):
    waiting = {}
    group_cost = {}
    tasks = 0
    for raw in rows:
        row = dict(raw)
        pair = (row["case_key"], row["rule"])
        if (
            pair in waiting
            or not row["tasks"]
            or row["state"] not in ("CONFLICT", "UNKNOWN")
        ):
            raise ValueError("Invalid pending pair")
        req = []
        for task in row["tasks"]:
            lookup = key(pair[0], task["source"], task["target"])
            cost = COST[task["action"]]
            group_cost[lookup] = max(group_cost.get(lookup, 0), cost)
            req.append(dict(task, lookup=lookup, cost=cost))
            tasks += 1
        row["tasks"] = req
        row["route"] = min((t["action"] for t in req), key=ORDER.index)
        waiting[pair] = row
    demand = {p: frozenset(t["lookup"] for t in r["tasks"]) for p, r in waiting.items()}
    independent = sum(t["cost"] for row in waiting.values() for t in row["tasks"])

    def cost(requests):
        return sum(group_cost[j] for j in requests)

    # Greedily choose complete request sets by weighted requests served per extra lookup cost.
    # Only the local plan changes after a lookup. Ties across cases use blinded keys.
    by_case = defaultdict(set)
    for p in waiting:
        by_case[p[0]].add(p)

    def weight(p):
        row = waiting[p]
        return 3 if row["state"] == "CONFLICT" else 2 if row["trace_flag"] else 1

    def plan(case):
        current = by_case[case]

        def priority(p):
            served = sum(weight(q) for q in current if demand[q] <= demand[p])
            return (
                -int(waiting[p]["state"] == "CONFLICT"),
                -Fraction(served, cost(demand[p])),
                -weight(p),
                p,
            )

        return min(map(priority, current))

    plans = {case: plan(case) for case in by_case}
    result = []
    while plans:
        *_, pair = min(plans.values())
        chosen = demand[pair]
        case = pair[0]
        current = by_case[case]
        served = sorted(
            (p for p in current if demand[p] <= chosen), key=lambda p: (p != pair, p)
        )
        for p in served:
            row = waiting[p]
            result.append(
                dict(
                    row, rank=len(result) + 1, new_cost=cost(chosen) if p == pair else 0
                )
            )
            current.remove(p)
        for p in current:
            demand[p] = demand[p] - chosen
        if current:
            plans[case] = plan(case)
        else:
            del plans[case]
    meta = {
        "pairs": len(result),
        "cases": len(by_case),
        "tasks": tasks,
        "lookups": len(group_cost),
        "independent_cost": independent,
        "shared_cost": sum(group_cost.values()),
    }
    if sum(r["new_cost"] for r in result) != meta["shared_cost"]:
        raise ValueError("Cost mismatch")
    return result, meta


def budgets(queue, labels):
    """A complete request set means all lookups attempted, never resolution."""
    prices = {}
    for row in queue:
        for t in row["tasks"]:
            prices[t["lookup"]] = max(prices.get(t["lookup"], 0), t["cost"])
    orders = {
        "case": sorted(queue, key=lambda x: (x["case_key"], x["rule"])),
        "trace": sorted(
            queue, key=lambda x: (not x["trace_flag"], x["case_key"], x["rule"])
        ),
        "cheap": sorted(
            queue,
            key=lambda x: (
                sum(t["cost"] for t in x["tasks"]),
                x["case_key"],
                x["rule"],
            ),
        ),
        "shared": queue,
    }
    rows = []
    for pct in (10, 20, 30, 50, 100):
        cap = (sum(prices.values()) * pct + 99) // 100
        for name, order in orders.items():
            acquired = set()
            spent = 0
            for item in order:
                needed = {t["lookup"] for t in item["tasks"]} - acquired
                extra = sum(prices[x] for x in needed)
                if spent + extra <= cap:
                    spent += extra
                    acquired.update(needed)
            served = [
                p for p in queue if all(t["lookup"] in acquired for t in p["tasks"])
            ]
            rows.append(
                {
                    "method": name,
                    "percent": pct,
                    "units": cap,
                    "spent": spent,
                    "lookups": len(acquired),
                    "pairs_addressed": len(served),
                    "technical_V": sum(
                        labels[p["case_key"]][p["rule"]] == "VIOLATION" for p in served
                    ),
                }
            )
    return rows
