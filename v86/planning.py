"""Schedule whole requests. A scheduled task is never treated as evidence."""

from collections import Counter, defaultdict
from fractions import Fraction
from math import ceil

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from v85 import review


def jobs(case, operator):
    pairs = defaultdict(set)
    flags, origins = set(), {}
    for task in review.tasks(case, operator):
        code = task["code"]
        pairs[code].add(task["task"])
        origins[task["task"]] = task["source"]
        if operator["rules"][code]["screen"]:
            flags.add(code)
    return {"pairs": dict(pairs), "flags": flags, "sources": origins}


def _balanced(pairs, costs, budget, opening):
    """General AND bundles. Charge shared tasks and case opening at most once."""
    if not pairs:
        return set()
    pairs = dict(sorted(pairs.items()))
    keys = sorted(costs)
    cases = sorted({c for c, _ in pairs})
    n, m, t = len(pairs), len(cases), len(keys)
    if sum(costs.values()) + opening * m <= budget:
        return set(keys)
    # Pair, lookup, opened case, all flags scheduled, continuous minimum service.
    index = {task: n + i for i, task in enumerate(keys)}
    floor = n + t + 2 * m
    rows, cols, coeff, lo, hi = [], [], [], [], []

    def limit(items, low=-np.inf, high=np.inf):
        for j, weight in items:
            rows.append(len(lo))
            cols.append(j)
            coeff.append(weight)
        lo.append(low)
        hi.append(high)

    by_case, groups, users = defaultdict(list), defaultdict(list), defaultdict(list)
    for i, ((cid, rule), tasks) in enumerate(pairs.items()):
        by_case[cid].append(i)
        groups[rule].append(i)
        if len(tasks) > 1:
            groups["multi"].append(i)
        for task in tasks:
            users[task].append(i)
            limit([(i, 1), (index[task], -1)], high=0)
        limit([(index[q], 1) for q in tasks] + [(i, -1)], high=len(tasks) - 1)
    for q, j in index.items():
        limit([(j, 1)] + [(i, -1) for i in users[q]], high=0)
    expense = [(index[q], costs[q]) for q in keys]
    for num, cid in enumerate(cases):
        indices = by_case[cid]
        entries = [(i, 1) for i in indices]
        k = len(indices)
        opened = n + t + num
        limit([*entries, (opened, -k)], 1 - k, 0)
        limit([*entries, (opened + m, -k)], 0, k - 1)
        expense.append((opened, opening))
    limit(expense, high=budget)
    for indices in groups.values():
        limit([(i, 1) for i in indices] + [(floor, -len(indices))], low=0)

    def solve(objective):
        matrix = coo_matrix((coeff, (rows, cols)), shape=(len(lo), floor + 1)).tocsc()
        result = milp(
            -objective,
            integrality=np.r_[np.ones(floor), 0],
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(matrix, lo, hi),
            options={"mip_rel_gap": 0},
        )
        if not result.success:
            raise RuntimeError("No verified optimal schedule")
        return result.x > 0.5

    total = np.zeros(floor + 1)
    total[:n] = 1
    best = int(solve(total)[:n].sum())
    limit([(i, 1) for i in range(n)], low=ceil(Fraction(95, 100) * best))
    service = np.zeros_like(total)
    service[floor] = 1
    fair = solve(service)
    minimum = min(Fraction(int(fair[g].sum()), len(g)) for g in groups.values())
    for g in groups.values():
        limit([(i, 1) for i in g], low=ceil(minimum * len(g)))
    # After ensuring service, favor more flags and then complete case bundles.
    objective = total * (m + 1) ** 2
    objective[n + t : n + t + m] = -1
    objective[n + t + m : floor] = m + 1
    selected = solve(objective)
    paid = {q for q, idx in index.items() if selected[idx]}
    expected = set().union(
        *(tasks for i, tasks in enumerate(pairs.values()) if selected[i])
    )
    if paid != expected or any(
        int(selected[g].sum()) < minimum * len(g) for g in groups.values()
    ):
        raise ValueError("Optimizer produced an inconsistent assignment")
    return paid


def plan(work, *, budget, opening=0, prices=None, goal="flags"):
    """Private schedule keyed by case and task. Unscheduled work remains in the queue."""
    if goal not in {"flags", "cases"} or any(
        type(x) is not int or x < 0 for x in (budget, opening)
    ):
        raise ValueError("Invalid goal or budget")
    if prices is None:
        prices = {}
    if any(type(x) is not int or x <= 0 for x in prices.values()):
        raise ValueError("Expected positive lookup prices")
    bundles, costs = {}, {}
    for cid, entry in work.items():
        for k, group in entry["pairs"].items():
            if not group:
                raise ValueError("Empty request")
            if goal == "flags" and k not in entry["flags"]:
                continue
            bundles[cid, k] = {(cid, q) for q in group}
            for q in group:
                costs[cid, q] = prices.get(entry["sources"][q], 1)
    if goal == "flags":
        paid = _balanced(bundles, costs, budget, opening)
    else:
        # Complete cases are disjoint. Sorting their whole costs maximizes their count.
        per_case = Counter()
        for (cid, _), price in costs.items():
            per_case[cid] += price
        selected = set()
        left = budget
        for cid in sorted(
            per_case, key=lambda c: (per_case[c], -len(work[c]["flags"]), c)
        ):
            cost = per_case[cid] + opening
            if cost > left:
                break
            left -= cost
            selected.add(cid)
        paid = {q for q in costs if q[0] in selected}
    ready = {
        (cid, k)
        for cid, entry in work.items()
        for k, tasks in entry["pairs"].items()
        if all((cid, q) in paid for q in tasks)
    }
    flags = {(cid, k) for cid, entry in work.items() for k in entry["flags"]}
    served = ready & flags
    touched = {cid for cid, _ in paid}
    spent = sum(costs[q] for q in paid) + len(touched) * opening
    # A lookup paid for a complete bundle may also help an unfinished rule.
    # Reject only purchases that serve no completed bundle.
    supported = set().union(
        *(tasks for pair, tasks in bundles.items() if pair in ready)
    )
    if spent > budget or paid != supported:
        raise ValueError("Unsupported lookup or budget overrun")
    stats = {
        "budget": budget,
        "spent": spent,
        "lookups": len(paid),
        "opened": len(touched),
        "flags": len(served),
        "by_rule": dict(Counter(k for _, k in served)),
        "multi": sum(len(work[c]["pairs"][k]) > 1 for c, k in served),
        "all_flags": sum(
            bool(work[c]["flags"]) and all((c, k) in served for k in work[c]["flags"])
            for c in touched
        ),
        "all_review": sum(
            all((c, k) in ready for k in work[c]["pairs"]) for c in touched
        ),
    }
    return paid, stats
