"""Adversarial diagnostics for the frozen BPIC2017 v2 development fixtures only.

Run python -m qa.probe_loan_v3_dev from the repository root.
This script emits aggregate counts, never a submission or a legal verdict.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

import pandas as pd

from src.evaluation import loan_retrieval as retrieval

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "results/loan/workflow_v2"
QA = ROOT / "results/loan/qa_v2_dev"
LOCK = ROOT / "configs/loan_benchmark_lock_v2.json"
LOCK_SHA = "1a8a36a9d6c53cf40b907e322ae7229154fae7c950b77a27e0725f1701c83856"


def checked(path, expected, *, lf=False):
    data = path.read_bytes()
    if lf:
        data = data.replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected digest for {path.name}")
    return data.decode("utf8")


def d2_probe(hashes):
    """Deliberately exploit shared batch structure without evaluating a predicate."""

    def rows(name):
        return [json.loads(s) for s in checked(DEV / name, hashes[name]).splitlines()]

    def signature(row):
        events = [
            {k: v for k, v in e.items() if k != "auxiliary"} for e in row["events"]
        ]
        return json.dumps([row["predicate"], events], sort_keys=True)

    batch = rows("dev.d2_blind.jsonl")
    counts = Counter((r["complete_history"], signature(r)) for r in batch)

    def guess(row):
        history, key = row["complete_history"], signature(row)
        pred, events = row["predicate"], row["events"]
        if counts[history, key] > 1:
            return "ENTAILED"
        if not history:
            if (
                pred["template"].startswith("Not ")
                and not counts[True, key]
                and any(e["concept:name"] == pred["a"] for e in events)
            ):
                return "CONTRADICTED"
            return "BASELESS"
        guard = pred["guard"]
        if guard and not any(e.get(guard[0]) is not None for e in events):
            return "BASELESS"
        if any(e.get("time:timestamp") is None for e in events):
            return "BASELESS"
        return "CONTRADICTED"

    guesses = {r["uid"]: guess(r) for r in batch}
    labels = {r["uid"]: r["workflow_label"] for r in rows("dev.d2_gold.jsonl")}
    if guesses.keys() != labels.keys() or len(guesses) != len(batch):
        raise ValueError("Mismatched D2 dev keys")
    return {
        "items": len(batch),
        "signature_multiplicities": dict(Counter(counts.values())),
        "correct_by_label": dict(
            Counter(actual for uid, actual in labels.items() if guesses[uid] == actual)
        ),
        "batch_shortcut_correct": sum(guesses[k] == v for k, v in labels.items()),
    }


def task_counts(rows):
    counts = Counter()
    roles = set()
    links = Counter()
    for row in rows:
        for task in row["review_tasks"]:
            counts[task["action"]] += 1
            if task["action"] == "verify_activity_mapping":
                roles.add(task["role"])
            if task["action"] == "link_events_to_offer":
                links.update((row["case_id"], k) for k in task["event_nodes"])
    return {
        "tasks": counts.total(),
        "by_action": dict(counts),
        "mapping_roles": len(roles),
        "link_references": links.total(),
        "distinct_link_events": len(links),
    }


def masked_linkage(graphs, seed, scenario):
    """Rank visible events by time only. Keep the original owner for scoring only."""
    totals = Counter()
    for graph in graphs:
        raw = {
            k: n
            for k, n in graph["nodes"].items()
            if n["label"] == "Event"
            and n["lifecycle"].lower() == "complete"
            and n["timestamp"]
        }
        # Whitelist visible fields to avoid reusing owner IDs from old graph edges.
        visible = {
            k: {
                a: n.get(a)
                for a in (
                    "activity",
                    "timestamp",
                    "lifecycle",
                    "raw_offer_id",
                    "event_id",
                    "raw_credit_score",
                )
            }
            for k, n in raw.items()
        }
        if scenario == "E2":
            visible = retrieval.perturb(visible, [], "E2", seed, graph["case_id"])
        for n in visible.values():
            if n["activity"] == "O_Accepted":
                if scenario == "all":
                    n["raw_offer_id"] = None
                n["event_id"] = None
        for trigger, earlier in retrieval.application_hits(visible).items():
            anchor = visible[trigger]
            if anchor["raw_offer_id"] or not earlier:
                continue
            cutoff = pd.Timestamp(anchor["timestamp"])
            latest_time = max(pd.Timestamp(visible[k]["timestamp"]) for k in earlier)
            latest = {
                k
                for k in earlier
                if pd.Timestamp(visible[k]["timestamp"]) == latest_time
            }
            returned = {
                n["raw_offer_id"]
                for n in visible.values()
                if n["activity"] == "O_Returned"
                and n["raw_offer_id"]
                and pd.Timestamp(n["timestamp"]) < cutoff
            }
            owners = {
                k: visible[k]["raw_offer_id"] or visible[k]["event_id"] for k in earlier
            }
            target = raw[trigger]["raw_offer_id"]
            true_nodes = {k for k, owner in owners.items() if owner == target}
            if len(true_nodes) != 1:
                raise ValueError("Probe requires one original reference per dev query")
            group = "single" if len(earlier) == 1 else "multiple"
            totals["queries"] += 1
            totals[group] += 1
            totals[group + "_latest_correct"] += int(latest == true_nodes)
            totals["latest_ties"] += int(len(latest) > 1)
            totals["latest_signal_differs"] += int(
                len(latest) == 1
                and retrieval.signal(visible, latest)
                != retrieval.signal(visible, true_nodes)
            )
            totals[group + "_one_returned_owner"] += int(len(returned) == 1)
            totals[group + "_one_returned_correct"] += int(returned == {target})
            # Targeted robustness example only. Removing every return by the
            # correct owner is equivalent to subtracting that owner from the set.
            if len(returned) == 2 and target in returned:
                totals["targeted_masks"] += 1
                remaining = returned - {target}
                totals["wrong_if_unique_is_trusted"] += int(
                    len(remaining) == 1 and target not in remaining
                )
    return dict(totals)


def main():
    lock = json.loads(checked(LOCK, LOCK_SHA, lf=True))
    for name in ("src/evaluation/loan_retrieval.py", "src/kg/loan_reasoner.py"):
        checked(ROOT / name, lock["sources_sha256_lf"][name], lf=True)
    metadata = json.loads((QA / "summary.json").read_text(encoding="utf8"))
    if metadata["lock_sha256"] != LOCK_SHA:
        raise ValueError("QA summary belongs to a different lock")

    def source(name):
        return checked(QA / name, metadata["sha256"][name])

    graphs = [json.loads(s) for s in source("check/context.jsonl").splitlines()]
    reference = json.loads(source("check/retrieval.json"))
    if len(graphs) != 125 or len({g["case_id"] for g in graphs}) != 125:
        raise ValueError("Expected the original public QA cohort")
    seed = reference["seed"]
    # Compare aggregate metrics only. Wall time and activity rankings differ.
    exact = retrieval.study(
        graphs, seed, True, [{"activity": "O_Create Offer", "cosine": 1.0}]
    )
    scenarios = reference["scenarios"]
    if set(scenarios) != set(retrieval.SCENARIOS):
        raise ValueError("Incomplete retrieval study")
    print(
        json.dumps(
            {
                "scope": "BPIC2017 v2 dev only. Post-hoc diagnostics.",
                "d2": d2_probe(lock["bundle_sha256"]),
                "review": task_counts(
                    json.loads(s) for s in source("check/expert.jsonl").splitlines()
                ),
                "retrieval": {
                    "scenario_count": len(scenarios),
                    "sql_and_graph_same_metrics": all(
                        v[group]["sql"] == v[group]["graph"]
                        for v in scenarios.values()
                        for group in ("all", "multi_offer")
                    ),
                    "exact_name_top3_same_metrics_as_minilm_top3": exact["scenarios"]
                    == scenarios,
                    "masked_E2_only": masked_linkage(graphs, seed, "E2"),
                    "masked_all": masked_linkage(graphs, seed, "all"),
                },
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
