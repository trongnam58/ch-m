"""Fixed lookup budget. Ranking never sees the technical reference."""

from collections import defaultdict
from math import ceil

from v5.graph import key


def rank(table, policy):
    if policy not in {
        "no_priority",
        "B6_grouped",
        "B8_verified",
        "model_first",
        "fewest_first",
    }:
        raise ValueError("Unknown search policy")
    tasks = defaultdict(set)
    for pair, row in table.items():
        if bool(row["lookups"]) != row["review"]:
            raise ValueError("Missing or detached lookup")
        for task in row["lookups"]:
            tasks[pair[0], task].add(pair)

    def order(identifier):
        members = tasks[identifier]
        flags = sum(table[p]["screen"] for p in members)
        hints = sum(identifier[1] in table[p]["high_tasks"] for p in members)
        tie = key("BPIC85-lookup", *identifier)
        if policy == "no_priority":
            return (tie,)
        if policy == "fewest_first":
            return (-flags, min(len(table[p]["lookups"]) for p in members), tie)
        if policy == "model_first":
            return (-hints, -flags, tie)
        return (-flags, -hints if policy == "B8_verified" else 0, tie)

    return [(gid, tasks[gid]) for gid in sorted(tasks, key=order)]


def measure(table, truth, *, cached):
    policies = ["no_priority", "B6_grouped", "fewest_first"]
    if cached:
        policies.extend(["B8_verified", "model_first"])
    orders = {p: rank(table, p) for p in policies}
    if set(table) != set(truth):
        raise ValueError("Reference mismatch")
    positives = {p for p, state in truth.items() if state == "VIOLATION"}
    result = {}
    for name, entries in orders.items():
        result[name] = {}
        for pct in (10, 20, 30, 50, 100):
            selected = entries[: ceil(len(entries) * pct / 100)]
            touched = {pair for _, members in selected for pair in members}
            selected_ids = {t for t, _ in selected}
            complete = {
                pair
                for pair in touched
                if all(
                    (pair[0], task) in selected_ids for task in table[pair]["lookups"]
                )
            }
            n = len(complete & positives)
            result[name][str(pct)] = {
                "tasks": len(selected),
                "cases": len({c for c, _ in touched}),
                "all_requests_scheduled": len(complete),
                "positives": len(positives),
                "positive_pairs_scheduled": n,
                "recall": n / len(positives) if positives else None,
            }
    return result


def tie_sensitivity(table, truth, *, cached, draws=1000):
    """Change random tie order only. These are not population confidence intervals."""
    import numpy as np

    tasks = dict(rank(table, "B6_grouped"))
    ids = sorted(tasks)
    flags = np.array([sum(table[p]["screen"] for p in tasks[k]) for k in ids])
    hints = np.array(
        [sum(k[1] in table[p]["high_tasks"] for p in tasks[k]) for k in ids]
    )
    costs = np.array([min(len(table[p]["lookups"]) for p in tasks[k]) for k in ids])
    columns = {"B6_grouped": np.zeros(len(ids)), "fewest_first": costs}
    if cached:
        columns["B8_verified"] = -hints
    positions = {t: i + 1 for i, t in enumerate(ids)}
    positives = [p for p, v in truth.items() if v == "VIOLATION" and table[p]["review"]]
    needs = np.zeros(
        (len(positives), max((len(table[p]["lookups"]) for p in positives), default=1)),
        dtype=int,
    )
    for i, p in enumerate(positives):
        required = [positions[p[0], x] for x in table[p]["lookups"]]
        needs[i, : len(required)] = required
    rng = np.random.default_rng(8501)
    samples = defaultdict(list)
    for _ in range(draws):
        tie = rng.random(len(ids))
        for name, secondary in columns.items():
            order = np.zeros(len(ids) + 1, dtype=int)
            order[np.lexsort((tie, secondary, -flags)) + 1] = np.arange(1, len(ids) + 1)
            last = order[needs].max(axis=1)
            samples[name].append(int((last <= ceil(len(ids) / 10)).sum()))
    return {
        "seed": 8501,
        "draws": draws,
        "slots": ceil(len(ids) / 10),
        "methods": {
            k: {
                "mean": float(np.mean(v)),
                "range95": np.quantile(v, [0.025, 0.975]).tolist(),
            }
            for k, v in samples.items()
        },
    }
