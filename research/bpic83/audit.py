"""Recompute dev counts without the original scorer. No D4 mode."""

import json
from collections import Counter, defaultdict
from itertools import chain

import numpy as np

from v5.graph import Graph, key
from v5.neural import bundle, fold
from v52 import controls
from v52.release import load
from v82.samples import row
from v83 import benchmark as bm
from v83 import edges, matched, release

from .inputs import DEV, SOURCE, verified


def require(condition, message):
    if not condition:
        raise ValueError(message)


def paired_delta(counts):
    """Two columns of confusion counts per application. Resample whole clusters."""
    if not counts:
        return None
    values = np.array([counts[k] for k in sorted(counts)], dtype=np.int64)
    draws = np.random.default_rng(601).integers(
        0, len(values), size=(3000, len(values))
    )
    weights = np.stack([np.bincount(idx, minlength=len(values)) for idx in draws])
    pooled = (weights @ values.reshape(len(values), 6)).reshape(-1, 2, 3)
    tp, fp, fn = pooled.transpose(2, 0, 1)
    valid = np.all(2 * tp + fp + fn > 0, axis=1)
    if not valid.any():
        return None
    f = 2 * tp[valid] / (2 * tp + fp + fn)[valid]
    return np.quantile(f[:, 0] - f[:, 1], [0.025, 0.975]).tolist()


def recount(cache, groups, labels, report):
    positive = "VIOLATION"
    labels_binary = {positive, "SATISFIED"}
    totals = defaultdict(Counter)
    pairs = defaultdict(lambda: np.zeros((2, 3), dtype=np.int64))
    visits = Counter()
    for scenario, selection in groups.items():
        family = scenario.split("/")[0]
        scope = (
            "clean"
            if scenario == "clean"
            else "common"
            if family in bm.COMMON
            else "extended"
        )
        visits[scope] += len(selection)
        for cid, uid in selection.items():
            prediction = cache[uid]
            for j, code in enumerate(bm.CODES):
                label = labels[cid][code]
                if label not in labels_binary:
                    continue
                for i, arm in enumerate(bm.ARMS):
                    called = prediction[i, j] == 1
                    if not called and label != positive:
                        continue
                    col = 0 if called and label == positive else 1 if called else 2
                    totals[scope, arm][("tp", "fp", "fn")[col]] += 1
                    if scope == "common" and arm in ("screen", "flag"):
                        pairs[cid][int(arm == "flag"), col] += 1
            if scope == "common":
                # Include applications contributing no positives and no flags.
                pairs[cid] += 0
    for scope in ("clean", "common", "extended"):
        require(visits[scope] == report[scope]["case_visits"], "Visit mismatch")
        for arm in bm.ARMS:
            m = report[scope]["methods"][arm]
            require(
                all(totals[scope, arm][k] == m[k] for k in ("tp", "fp", "fn")),
                "Confusion matrix mismatch",
            )
    expected = report["bootstrap"]["common"]["delta_f1"]["screen_minus_flag"]["ci95"]
    require(
        np.allclose(paired_delta(pairs), expected, rtol=0, atol=1e-12),
        "Bootstrap mismatch",
    )
    return {
        "counts_verified": len(bm.ARMS) * 3,
        "primary_ci95": expected,
        "visits": dict(visits),
    }


def object_probes(upstream):
    """Paired fixtures share the same activities and times. Only an offer ID changes."""
    counts = []
    for rule, trigger in (
        ("R05", "O_Created"),
        ("R07", "O_Accepted"),
        ("R09", None),
        ("R16", "O_Cancelled"),
    ):
        for valid in (True, False):
            rows = [
                row("a", "A_Create Application", 0),
                row("x", "O_Create Offer", 1),
                row("y", "O_Create Offer", 2),
            ]
            if trigger:
                rows.append(row("e", trigger, 3 if rule == "R05" else 6, "x"))
            else:
                rows.append(row("other", "O_Sent (mail and online)", 3, "y"))
            rows.append(row("s", "O_Sent (mail and online)", 4, "x" if valid else "y"))
            rows = controls.visible(rows)
            expected = "SATISFIED" if valid else "VIOLATION"
            outcomes = matched.compare(rows)
            states = {name: result[rule]["state"] for name, result in outcomes.items()}
            require(set(states.values()) == {expected}, "Unexpected object status")
            counts.append(
                {
                    "rule": rule,
                    "same_offer": valid,
                    "expected": expected,
                    **states,
                    "github": upstream(rows)[rule],
                }
            )
    return counts


def audit():
    release.ready(SOURCE, DEV)
    report = verified("dev")["stress"]
    logs, _ = load("dev", False)
    _, ledger = release._paths("dev")
    _, sha, saved, selectors = bm.base._ledger(ledger)
    upstream = controls.github()
    probes = object_probes(upstream)
    folds = Counter()
    hidden = 0
    for cid, rows in sorted(logs.items()):
        visible = controls.visible(rows)
        require(all("_position" not in r for r in visible), "Order metadata escaped")
        uid = selectors["clean"][key(cid)]
        require(bm.base._fresh(visible, upstream) == saved[uid], "Stale comparator")
        graph = Graph.build(rows, edges._SOURCE)
        name = fold(graph)
        require(name in bundle()["models"] and name != "None", "Wrong dev assignment")
        folds[name] += 1
        for q in graph.events:
            if q.act not in edges.STAGES or not q.owner or graph.issue(q, True):
                continue
            prefix = edges._prefix(graph, q)
            view, query = edges._view(prefix, q, frozenset())
            require(
                query.owner is None
                and all(e is query or e.time < query.time for e in view.events),
                "Leaking prefix",
            )
            hidden += 1
    print(
        "Dev controls and prefixes verified. Recomputing the stress grid...", flush=True
    )
    cache, groups, _, _, empty = bm._predict(logs, saved, selectors)
    # Reference labels enter this independent recount only after predictions.
    raw = ledger / "ledger.jsonl"
    require(release.digest(raw) == sha, "Ledger changed")
    labels = next(
        item["reference"]
        for item in map(json.loads, raw.read_bytes().splitlines())
        if item.get("scenario") == "clean"
    )
    result = recount(cache, groups, labels, report)
    require(set(labels) == set(selectors["clean"]), "Unpaired clean cases")
    require(
        set(cache) >= set(chain.from_iterable(x.values() for x in groups.values())),
        "Missing predictions",
    )
    return result | {
        "status": "PASS",
        "cohort": "dev",
        "cases": len(logs),
        "empty_views": len(empty),
        "prefix_checks": hidden,
        "assigned_folds": len(folds),
        "synthetic_object_probes": probes,
        "reference": "internal_proxy",
        "source_sha256": SOURCE,
        "dev_manifest": DEV,
        "d4_opened": False,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, sort_keys=True))
