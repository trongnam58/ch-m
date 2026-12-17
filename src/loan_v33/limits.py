"""Exact, replayable comparisons. No simulated availability is attributed to real cases."""

from itertools import product
from math import prod

from src.loan_v32 import limits as base

from . import PROTOCOL, acquisition

R, B, S, X, Y = base.ACTIONS


def evaluate(cases, budget, *, seed=None):
    solved = reads = conflicts = 0
    for w in cases:
        reader = base.Reader(w, budget)
        run = acquisition.session(
            base.VIEW,
            reader,
            budget,
            alternatives=True,
            model="independent" if seed is not None else None,
            seed=seed,
        )
        proof = run["proof"]
        certified = w.proved(reader.history)
        if certified != (run["stop"] == "resolved") or run["cost"] != len(
            reader.history
        ):
            raise ValueError("Inconsistent certificate or cost")
        if certified:
            score = w.x if w.owner == "x" else w.y
            if proof["confirmed"] != w.owner or proof["status"] != (
                "ZERO" if score == "0" else "POSITIVE"
            ):
                raise ValueError("Incorrect simulated proof")
        solved += certified
        reads += run["cost"]
        conflicts += run["stop"] == "conflict"
    return {"solved": solved, "reads": reads, "conflicts": conflicts}


def source_groups():
    legacy = base.source_groups()
    observed = [base.compare(base.special_cases((R, k)), 3)["v32"] for k in (B, S)]
    legacy["v32"] = {
        "solved": sum(p.solved for p in observed),
        "reads": sum(p.reads for p in observed),
    }
    cases = tuple(w for k in (B, S) for w in base.special_cases((R, k)))
    legacy["v33_adaptive"] = evaluate(cases, 3)
    return legacy


def sensitivity():
    # Enumerate allocation arms on the common public view before creating a vault.
    seeds = {}
    prices = dict.fromkeys(base.ACTIONS, 1)
    for token in map(str, range(100)):
        arm = acquisition.mixture(base.VIEW, prices, 3, "independent", token, False)[
            "first"
        ]
        seeds.setdefault(arm, token)
        if len(seeds) == 3:
            break
    scenarios = []
    worlds = {}
    trials = {}
    for rates in product((1, 2, 3), repeat=3):
        cases = []
        for bits in product((False, True), repeat=3):
            present = {a for a, b in zip((R, B, S), bits, strict=True) if b}
            weight = prod(k if b else 4 - k for k, b in zip(rates, bits, strict=True))
            for owner in "xy":
                w = base.World(owner, "700", "0", frozenset(present | {X, Y}))
                if w not in trials:
                    trials[w] = [evaluate([w], 3, seed=seeds[a]) for a in (R, B, S)]
                cases.extend([w] * weight)
        worlds[rates] = tuple(cases)
        best = base.online_bound(tuple(cases), 3)
        branches = [
            {
                "solved": sum(trials[w][i]["solved"] for w in cases),
                "reads": sum(trials[w][i]["reads"] for w in cases),
            }
            for i in range(3)
        ]
        if max(o["solved"] for o in branches) != best.solved:
            raise ValueError("Strategy replay disagrees with optimal tree")
        scenarios.append(
            {
                "rates_quarters": list(rates),
                "branches_R_B_S": branches,
                "optimum": best._asdict(),
                "adaptive": evaluate(cases, 3),
            }
        )
    bounds = {}
    for name, adversary in (
        ("independent", [(1, 3, 3), (3, 3, 1), (3, 1, 3)]),
        ("symmetric", [(1, 3, 3)] + [(3, 1, 1)] * 3),
    ):
        weights = PROTOCOL["minimax"][name]
        panel = [
            p
            for p in scenarios
            if name == "independent" or p["rates_quarters"][1] == p["rates_quarters"][2]
        ]
        for scenario in panel:
            scenario.setdefault("expected", {})[name] = {
                metric: sum(
                    weight * arm[metric]
                    for weight, arm in zip(
                        weights, scenario["branches_R_B_S"], strict=True
                    )
                )
                / sum(weights)
                for metric in ("solved", "reads")
            }
        regret = max(
            p["optimum"]["solved"] * sum(weights)
            - sum(
                o["solved"] * k
                for o, k in zip(p["branches_R_B_S"], weights, strict=True)
            )
            for p in panel
        )
        pooled = tuple(w for i in adversary for w in worlds[i])
        lower = (
            sum(base.online_bound(worlds[i], 3).solved for i in adversary)
            - base.online_bound(pooled, 3).solved
        )
        if regret * len(adversary) != lower * sum(weights):
            raise ValueError("Minimax bound mismatch")
        bounds[name] = {
            "scenarios": len(panel),
            "max_expected_shortfall_per_128": regret / sum(weights),
            "adaptive_worst_shortfall_per_128": max(
                p["optimum"]["solved"] - p["adaptive"]["solved"] for p in panel
            ),
            "adaptive_suboptimal": sum(
                p["adaptive"]["solved"] < p["optimum"]["solved"] for p in panel
            ),
        }
    pooled = base.online_bound(base.special_cases((R, B, S)), 3)
    shortfall = max(
        3 * int(w.proved(base.ACTIONS)) - sum(t["solved"] for t in results)
        for w, results in trials.items()
    )
    if (6 - pooled.solved) != 2 * shortfall:
        raise ValueError("Dependent-source bound mismatch")
    return {
        "arbitrary_joint_worst_expected_shortfall": shortfall / 3,
        "mass_per_scenario": 128,
        "unique_worlds": len(trials),
        "bounds": bounds,
        "scenarios": scenarios,
    }


def report():
    report = base.report()
    report["public_source_profiles"] = source_groups()
    for row in report["uniform"]:
        row["methods"]["v33_adaptive"] = evaluate(base.panel(), row["budget"])
    report["alternative_sources"] = sensitivity()
    return report
