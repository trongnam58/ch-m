"""Exploratory dev scheduling at fixed lookup budgets. No outcomes or human times."""

from collections import Counter, defaultdict
from fractions import Fraction
from math import ceil

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from v85 import capacity, metrics

BUDGETS = (105, 210, 240)
RETAIN = Fraction(95, 100)


def _summarize(jobs, selected):
    """Count scheduled requests, even if the actual response could be empty."""
    ready = {p for p, tasks in jobs.items() if tasks <= selected}
    touched = {p for p, tasks in jobs.items() if tasks & selected}
    cases = {case for case, _ in ready}
    incomplete = {case for case, _ in jobs.keys() - ready}
    by_rule = Counter(rule for _, rule in ready)
    return {
        "lookups": len(selected),
        "scheduled_flags": len(ready),
        "partly_scheduled_flags": len(touched - ready),
        "cases_with_scheduled_flag": len(cases),
        "cases_with_all_flags_scheduled": len(cases - incomplete),
        "multi_lookup_flags": sum(len(jobs[p]) > 1 for p in ready),
        "by_rule": {rule: by_rule[rule] for rule in sorted({r for _, r in jobs})},
    }


def _problem(jobs):
    pairs = sorted(jobs)
    by_case, by_rule = defaultdict(list), defaultdict(list)
    for i, (case, rule) in enumerate(pairs):
        by_case[case].append(i)
        by_rule[rule].append(i)
    costs = np.array([len(jobs[p]) for p in pairs])
    if not pairs or not costs.min() or costs.sum() != len(set().union(*jobs.values())):
        raise ValueError("Expected disjoint non-empty flagged lookup sets")
    # Under this checked condition, cheapest whole bundles give the exact ceiling.
    cumulative = np.cumsum(np.sort(costs))
    groups = list(by_rule.values()) + [np.flatnonzero(costs > 1)]
    groups = [g for g in groups if len(g)]
    n, m = len(pairs), len(by_case)
    # Binary pair decisions, any/all flags per case, and continuous service floor.
    d = n + 2 * m + 1
    basis = np.eye(d)
    x, seen, full, floor = np.split(basis, [n, n + m, n + 2 * m])
    floor = floor[0]
    constraints = []
    for indices, any_flag, all_flags in zip(by_case.values(), seen, full):
        number = x[indices].sum(axis=0)
        size = len(indices)
        constraints.extend(
            [
                LinearConstraint(number - size * any_flag, 1 - size, 0),
                LinearConstraint(number - size * all_flags, 0, size - 1),
            ]
        )
    for group in groups:
        constraints.append(
            LinearConstraint(x[group].sum(axis=0) - len(group) * floor, 0)
        )
    return pairs, groups, costs, cumulative, x, seen, full, floor, constraints


def _cost_sensitivity(jobs, simple, balanced):
    """Independent snapshot with at least the balanced service floor and case count."""
    pairs, _, costs, _, x, seen, full, _, constraints = _problem(jobs)
    quota = balanced["cases_with_all_flags_scheduled"]
    n = len(pairs)
    d = x.shape[1]
    target = simple["scheduled_flags"]
    limits = constraints + [
        LinearConstraint(x.sum(axis=0), target, target),
        LinearConstraint(full.sum(axis=0), quota),
    ]
    pool = _summarize(jobs, set().union(*jobs.values()))
    for code, count in pool["by_rule"].items():
        assert count > 0
        idx = [i for i, p in enumerate(pairs) if p[1] == code]
        limits.append(LinearConstraint(x[idx].sum(axis=0), balanced["by_rule"][code]))
    multi = np.flatnonzero(costs > 1)
    limits.append(
        LinearConstraint(x[multi].sum(axis=0), balanced["multi_lookup_flags"])
    )
    outputs = {}
    for price in (0, 1, 2, 5):
        cost = costs @ x + price * seen.sum(axis=0)
        # Fewer opens as a tie-break, then more cases with all flags scheduled.
        scale = n + 1
        result = milp(
            scale**2 * cost + scale * seen.sum(axis=0) - full.sum(axis=0),
            integrality=np.r_[np.ones(d - 1), 0],
            bounds=Bounds(np.zeros(d), np.ones(d)),
            constraints=limits,
            options={"mip_rel_gap": 0},
        )
        if not result.success:
            raise RuntimeError(result.message)
        chosen = np.flatnonzero(result.x[:n] > 0.5)
        row = _summarize(jobs, set().union(*(jobs[pairs[i]] for i in chosen)))
        assert row["scheduled_flags"] == target
        assert row["cases_with_all_flags_scheduled"] >= quota
        assert row["multi_lookup_flags"] >= balanced["multi_lookup_flags"]
        assert all(row["by_rule"][k] >= v for k, v in balanced["by_rule"].items())
        outputs[price] = {
            "fewest_cost": simple["lookups"]
            + price * simple["cases_with_scheduled_flag"],
            "minimum_cost": row["lookups"] + price * row["cases_with_scheduled_flag"],
            "allocation": row,
        }
    return outputs


def _nested(jobs):
    """Each step keeps prior assignments, but the retention floor uses a fresh optimum."""
    pairs, groups, costs, cumulative, x, seen, full, floor, constraints = _problem(jobs)
    n, m, d = len(pairs), len(seen), x.shape[1]
    previous = set()
    for budget in BUDGETS:
        ceiling = int(np.searchsorted(cumulative, budget, side="right"))
        minimum = ceil(RETAIN * ceiling)
        lower = np.zeros(d)
        lower[sorted(previous)] = 1
        limits = constraints + [
            LinearConstraint(costs @ x, ub=budget),
            LinearConstraint(x.sum(axis=0), minimum),
        ]

        def maximize(objective, *, lower=lower, limits=limits, budget=budget):
            result = milp(
                -objective,
                integrality=np.r_[np.ones(d - 1), 0],
                bounds=Bounds(lower, np.ones(d)),
                constraints=limits,
                options={"mip_rel_gap": 0},
            )
            if not result.success:
                raise RuntimeError(f"Budget {budget}: {result.message}")
            return set(np.flatnonzero(result.x[:n] > 0.5))

        # Optimize the weakest rule or multi-lookup stratum before breaking ties.
        first = maximize(floor)
        ratio = min(Fraction(len(first.intersection(g)), len(g)) for g in groups)
        for group in groups:
            limits.append(
                LinearConstraint(x[group].sum(axis=0), ceil(ratio * len(group)))
            )
        # One more scheduled flag outweighs any change in both case counts.
        base = m + 1
        chosen = maximize(base**2 * x.sum(0) + base * seen.sum(0) + full.sum(0))
        selected = set().union(*(jobs[pairs[i]] for i in chosen))
        if (
            not previous <= chosen
            or not minimum <= len(chosen) <= ceiling
            or len(selected) > budget
            or any(len(chosen.intersection(g)) < ratio * len(g) for g in groups)
        ):
            raise RuntimeError("Invalid nested allocation")
        previous = chosen
        yield budget, ceiling, selected


def study(logs):
    """Return aggregates for logs from v85.baseline.inputs(), with no model replies."""
    inferred, _ = metrics.infer(logs, {})
    table = {
        p: {
            "lookups": row["lookups"],
            "screen": row["screen"],
            "review": row["review"],
            "high_tasks": set(),
        }
        for p, row in inferred.items()
    }
    ordered = [task for task, _ in capacity.rank(table, "fewest_first")]
    jobs = {
        p: {(p[0], task) for task in row["lookups"]}
        for p, row in table.items()
        if row["screen"] and row["review"]
    }
    output = {
        "scheduling_only": True,
        "cost_per_lookup": 1,
        "case_opening_cost": 0,
        "minimum_retained_fraction": float(RETAIN),
        "queue_lookups": len(ordered),
        "flagged_pool": _summarize(jobs, set().union(*jobs.values())),
        "budgets": {
            str(budget): {
                "max_flags_without_fairness": ceiling,
                "fewest_first": _summarize(jobs, set(ordered[:budget])),
                "balanced_nested": _summarize(jobs, selected),
            }
            for budget, ceiling, selected in _nested(jobs)
        },
    }
    first = output["budgets"][str(BUDGETS[0])]
    output["opening_price_sensitivity"] = _cost_sensitivity(
        jobs, first["fewest_first"], first["balanced_nested"]
    )
    return output
