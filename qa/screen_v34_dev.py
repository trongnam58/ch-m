"""Screen v3.4 development data for preconditions of the post-lock findings.

Run from the repository root with python -m qa.screen_v34_dev.
Only development inputs and aggregates are used, never individual case outputs.
"""

import json
from collections import Counter

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp
from src.loan_v34 import benchmark, dataset, evidence, release, workflow


def screen():
    lock = release.check(
        "53874ad176126671be20fef75606af8ef30a85ecc83151a4d141c63aac2a0d03"
    )
    q = release.BASE / "sample/review/queue.jsonl"
    workflow.check_queue(q)
    items, design = dataset.cohort(d4.DEV_LOG, "dev", [])
    if design["private_reference_sha256"] != release.PROTOCOL["dev_reference"]:
        raise ValueError("Unexpected reference")
    counts = Counter()
    for case in common.lines(q):
        counts["applications"] += 1
        rows = [evidence.normalize(e) for e in case["events"]]
        anchors = [e for e in rows if evidence.is_anchor(e)]
        counts["multiple_anchors"] += len(anchors) > 1
        counts["undated"] += any(e["time"] is None for e in rows)
        counts["multiple_scopes"] += (
            len({(e.get("source"), e.get("version")) for e in rows}) > 1
        )
        counts["missing_anchor_fields"] += any(
            not all(e[k] for k in ("lifecycle", "event_id", "offer_id", "time"))
            for e in anchors
        )
        counts["combined_history_score_gaps"] += any(
            {"assessment_selection", "score"} <= set(p["gaps"])
            for p in case["assistance"]
        )
        if not anchors:
            continue
        counts["activated"] += 1
        stop = (
            min(timestamp(a["time"]) for a in anchors if a["time"])
            if any(a["time"] for a in anchors)
            else None
        )
        creates = [
            e
            for e in rows
            if e["activity"] == d4.CREATE
            and (not e["time"] or (stop is not None and timestamp(e["time"]) <= stop))
            and e["lifecycle"] in ("complete", "")
        ]
        counts["at_least_three_creates"] += len(creates) >= 3
        counts["missing_create_lifecycle"] += any(not e["lifecycle"] for e in creates)
        ids = [e["event_id"] for e in creates if e["event_id"]]
        counts["reused_creation_id"] += len(ids) != len(set(ids))
    ranks = common.read(release.BASE / "dev/results/rankings.json")
    multi = Counter()
    for item in items:
        rows = dataset.blind(item["events"])
        (anchor,) = (e for e in rows if evidence.is_anchor(e))
        cutoff = timestamp(anchor["time"])
        for label, activity in (("create", d4.CREATE), ("return", d4.RETURN)):
            multi[label + "_at_acceptance"] += any(
                e["activity"] == activity
                and e["lifecycle"] == "complete"
                and timestamp(e["time"]) == cutoff
                for e in rows
            )
        n = sum(
            e["activity"] == d4.CREATE and e["lifecycle"] == "complete" for e in rows
        )
        if n > 1:
            multi["applications"] += 1
            pred = benchmark.predict_one(rows, ranks)
            multi["single_candidate"] += pred["B5"]["pool_size"] < 2
            returned = {
                e["offer_id"]
                for e in rows
                if e["lifecycle"] == "complete"
                and e["activity"] == d4.RETURN
                and e["offer_id"]
                and timestamp(e["time"]) < cutoff
            }
            multi["unique_returned_owner_is_target"] += returned == {item["owner"]}
            for name in ("B1", "B5", "B6", "last_return", "one_returned"):
                p = pred[name]
                multi[name + "_top1"] += benchmark.ranking_hit(
                    p["candidates"], item["owner"], p.get("top_tied", False)
                )["top1"]
    return {"lock": lock, "queue": counts, "D4_dev": len(items), "ranking_dev": multi}


if __name__ == "__main__":
    print(json.dumps(screen(), sort_keys=True, indent=2))
