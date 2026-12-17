"""Dev-only, after preparing the development outputs for v3.5."""

from collections import Counter

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp
from src.loan_v34 import benchmark as prior_benchmark
from src.loan_v34 import dataset as prior_dataset
from src.loan_v35 import benchmark, dataset, human, release, study


def test_dev_controls_and_return_ablation():
    items, _ = dataset.cohort(d4.DEV_LOG, "dev", [])
    frozen = common.read(release.BASE / "dev/results/rankings.json")
    queue = common.lines(release.BASE / "sample/review/queue.jsonl")
    tally = Counter()
    for case in queue:
        events = case["events"]
        tally["multi_accept"] += sum(e["activity"] == d4.ACCEPT for e in events) > 1
        tally["missing_time"] += any(not e["time"] for e in events)
        raw, _ = human.project(case)
        if not raw:
            continue
        tally["raw"] += 1
        for activity in (d4.CREATE, d4.RETURN, d4.ACCEPT):
            related = [e for e in raw["events"] if e["activity"] == activity]
            tally["same_activity_time"] += len({e["time"] for e in related}) < len(
                related
            )
            tally["missing_lifecycle"] += sum(not e["lifecycle"] for e in related)
            tally["reused_event_id"] += len({e["event_id"] for e in related}) < len(
                related
            )
        p = human.assisted(raw)["assistance"][0]
        answer = {
            "answer": p["status"].lower(),
            "basis": "verified_creation",
            "supports": [[int(x.split(":")[1]) for x in p["witnesses"]]],
        }
        tally["reference_issues"] += bool(
            study.problems(raw, raw["triggers"][0], answer)
        )
    print("Queue", len(queue), tally)
    assert tally["raw"] == len(items) == 64 and not tally["reference_issues"]
    for mode in ("all", "no_return", "no_offer_links"):
        hits = Counter()
        for item in items:
            v = dataset.blind(item["events"])
            a = next(e for e in v if e["activity"] == d4.ACCEPT)
            if (
                len(
                    {
                        e["event_id"]
                        for e in v
                        if e["activity"] == d4.CREATE
                        and e["lifecycle"] == "complete"
                        and timestamp(e["time"]) < timestamp(a["time"])
                    }
                )
                <= 1
            ):
                continue
            if mode == "no_return":
                v = [e for e in v if e["activity"] != d4.RETURN]
            if mode == "no_offer_links":
                v = [dict(e, offer_id=None) for e in v]
            pred = benchmark.predict_one(v, frozen)
            hits["n"] += 1
            top = {}
            for m in ("B1", "B5", "B6", "latest", "last_return"):
                p = pred[m]
                top[m] = benchmark.ranking_hit(
                    p["candidates"], item["owner"], p.get("top_tied", False)
                )["top1"]
                hits[m] += top[m]
                hits[m + "_proposed"] += bool(p["candidates"])
            hits["B6_wins"] += int(top["B6"] and not top["B5"])
            hits["B5_wins"] += int(top["B5"] and not top["B6"])
        print(mode, hits)
        report = common.read(release.BASE / "dev/results/metrics.json")["neural_study"]
        measured = report["paired_panels"]["natural" if mode == "all" else mode]
        assert hits["n"] == measured["n"] == 14
        for name, s in measured["methods"].items():
            assert hits[name] == s["top1"]
            assert hits[name + "_proposed"] == s["proposed"]
        assert measured["B6_vs"]["B5"]["wins"] == hits["B6_wins"]
        assert measured["B6_vs"]["B5"]["losses"] == hits["B5_wins"]


def test_dev_replay_matches_v34_at_application_level():
    previous, _ = prior_dataset.cohort(d4.DEV_LOG, "dev", [])
    saved = common.lines(release.BASE / "dev/results/predictions.jsonl")
    ranks = common.read(release.BASE / "dev/results/rankings.json")
    assert len(saved) == len(previous) == 64
    for old, new in zip(
        prior_benchmark.predictions(previous, ranks), saved, strict=True
    ):
        assert common.encode(old) == common.encode(new)
