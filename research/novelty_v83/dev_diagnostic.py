"""Post-hoc v8.3 diagnostic. Dev only, no saved rows or model updates.

Run at the repository root with python -B -m research.novelty_v83.dev_diagnostic.
Both loss mechanisms use the same selected creations per query/seed/rate.
"""

import json
from collections import Counter, defaultdict

import numpy as np

from research.bpic83.inputs import DEV, SOURCE, verified
from v5.graph import CREATE, CREATED, STAGES, Graph, check_link
from v52.release import load
from v82.samples import row
from v83 import edges

POLICIES = ("v82", "possible_orphan")
MODES = ("origin", "joint")


def witness():
    """A hidden target and a surviving target yield identical observed rows."""
    public = None
    for owner in ["A", "B"]:
        rows = [row("A", CREATE, 1), row("B", CREATE, 2), row("q", CREATED, 3, owner)]
        g = Graph.build(rows, edges._SOURCE)
        if check_link(g, g.one("q"), owner, confirm=True) is not None:
            raise ValueError("Invalid link in the complete history")
        observed = [rows[0], dict(rows[2], OfferID=None)]
        if public is not None and observed != public:
            raise ValueError("The two histories were distinguishable")
        public = observed
    answer = edges.suggest(public, "q")
    if answer["feasible"] != 1 or answer["proposed_offer"] != "A" or answer["updates"]:
        raise ValueError("Unexpected policy on the synthetic pair")
    return {
        "valid_histories": 2,
        "distinct_observations": 1,
        "feasible": 1,
        "correct_on_pair": 1,
    }


def _intervals(clusters):
    """Post-hoc paired resampling. Never treat masks as independent people."""
    values = np.array([clusters[cid] for cid in sorted(clusters)], dtype=np.int64)
    rng = np.random.default_rng(8001)
    sample = rng.integers(0, len(values), size=(2000, len(values)))
    draws = values[sample].sum(axis=1)
    valid = draws[:, 0] > 0
    estimates = {}
    for index, name in enumerate(
        ("wrong_avoided_origin", "correct_deferred_origin", "wrong_avoided_joint"), 1
    ):
        rates = draws[valid, index] / draws[valid, 0]
        estimates[name] = {
            "per_visit": float(values[:, index].sum() / values[:, 0].sum()),
            "ci95": np.quantile(rates, [0.025, 0.975]).tolist(),
        }
    return {
        "applications": len(values),
        "visits": int(values[:, 0].sum()),
        "seed": 8001,
        "draws": int(valid.sum()),
        "estimates": estimates,
    }


def diagnose():
    original = verified("dev")
    logs, _ = load("dev", False)
    counts = defaultdict(Counter)
    affected = defaultdict(set)
    periods = Counter()
    strata = defaultdict(Counter)
    issued = defaultdict(Counter)
    clusters = defaultdict(lambda: [0, 0, 0, 0])
    for cid, rows in sorted(logs.items()):
        g = Graph.build(rows, edges._SOURCE)
        for q in g.events:
            if q.act not in STAGES or not q.owner or g.issue(q, True):
                continue
            history = edges._prefix(g, q)
            truth = next(
                i for i, event in enumerate(history) if event is g.origin(q.owner)
            )
            creations = {i for i, x in enumerate(history) if x.act == CREATE}
            full, query = edges._view(history, q, frozenset())
            cache = {}
            previous = None
            for mode, rate, mask in edges._masks(cid, history):
                if mode not in MODES:
                    continue
                if mask not in cache:
                    cache[mask] = edges._choices(*edges._view(history, q, mask))
                selected, feasible, source, _ = cache[mask]
                absent = truth in mask
                for policy in POLICIES:
                    owner = selected[policy]
                    outcome = (
                        "abstain"
                        if not owner
                        else "correct"
                        if owner == q.owner
                        else "wrong"
                    )
                    counts[mode, str(rate), "absent" if absent else "retained", policy][
                        outcome
                    ] += 1
                    if mode == "joint" and policy == "possible_orphan" and owner:
                        issued[source][outcome] += 1
                if (
                    selected["possible_orphan"]
                    and selected["possible_orphan"] != selected["v82"]
                ):
                    raise ValueError("The guard must only defer")
                removed = selected["v82"] if not selected["possible_orphan"] else None
                if mode == "origin":
                    clusters[cid][0] += 1
                    if removed:
                        clusters[cid][1 if removed != q.owner else 2] += 1
                    previous = rate, mask, selected
                    continue
                if removed and removed != q.owner:
                    clusters[cid][3] += 1
                if previous is None or previous[:2] != (rate, mask & creations):
                    raise ValueError("Unpaired creation masks")
                old = previous[2]
                previous = None
                if not absent:
                    continue
                periods["visits"] += 1
                affected["eligible"].add((cid, q.eid))
                if old["v82"] != selected["v82"]:
                    periods["baseline_changed"] += 1
                if old["possible_orphan"] is None and selected["possible_orphan"]:
                    periods["deferred_then_wrong"] += 1
                owner = selected["possible_orphan"]
                if not owner:
                    continue
                affected["wrong"].add((cid, q.eid))
                periods["joint_wrong"] += 1
                strata["issuer"][source] += 1
                strata["n_feasible"][str(len(feasible))] += 1
                # Could the proposed ID and recorded ID each pass structural checks
                # even in the intact prefix with just the query target hidden?
                if all(check_link(full, query, x) is None for x in (owner, q.owner)):
                    periods["two_valid_in_full_prefix"] += 1
                    affected["two_valid"].add((cid, q.eid))
            if previous is not None:
                raise ValueError("Unpaired final mask")
    ref = original["edges"]["sensitivity"]
    checks = 0
    for mode in MODES:
        for rate in ref[mode]:
            for part in ("absent", "retained"):
                for policy in POLICIES:
                    key = mode, rate, part, policy
                    for field in ("wrong", "correct", "abstain"):
                        if (
                            counts[key][field]
                            != ref[mode][rate][part]["arms"][policy][field]
                        ):
                            raise ValueError(
                                "Dev diagnostic disagrees with archived outcomes"
                            )
                        checks += 1
    return {
        "split": "dev",
        "source": SOURCE,
        "manifest": DEV,
        "cross_checks": checks,
        "toy_pair": witness(),
        "absent": dict(periods),
        "joint_wrong": dict(strata),
        "joint_issued_all": dict(issued),
        "cluster_bootstrap": _intervals(clusters),
        "distinct": {
            k: {"queries": len(group), "applications": len({cid for cid, _ in group})}
            for k, group in affected.items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(diagnose(), indent=2, sort_keys=True))
