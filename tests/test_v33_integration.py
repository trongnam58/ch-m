"""Synthetic end-to-end acceptance checks for the v3.3 release."""

import csv
from argparse import Namespace
from copy import deepcopy
from itertools import combinations_with_replacement, product

import pandas as pd
import pytest

from src.loan_v3 import common, d4
from src.loan_v32 import limits as sim
from src.loan_v33 import acquisition as acq
from src.loan_v33 import (
    benchmark,
    dataset,
    evidence,
    human,
    limits,
    release,
    study,
    workflow,
)


def record(activity, minute, eid, offer=None, score=None):
    t = f"2016-01-01T00:{minute:02}:00Z" if minute is not None else None
    return d4.record(activity, t, eid, offer, score)


X = record(d4.CREATE, 1, "b", "x", "700")
A = record(d4.ACCEPT, 3, "a", "x")


def frame(case, rows):
    return pd.DataFrame(
        [
            {
                d4.CASE: case,
                d4.ACT: e["activity"],
                d4.TIME: pd.Timestamp(e["time"]),
                d4.LIFE: e["lifecycle"],
                "EventID": e["event_id"],
                "OfferID": e["offer_id"],
                "CreditScore": e["score"],
                "case:ApplicationType": "New credit",
                "source": e.get("source", "A"),
                "version": e.get("version", "1"),
            }
            for e in rows
        ]
    )


def run(tmp_path, rows):
    source = tmp_path / "source.parquet"
    pd.concat([frame(k, rows) for k in ("one", "two")]).to_parquet(source, index=False)
    workflow.workflow(Namespace(events=source, out=tmp_path / "run"))
    return tmp_path / "run/review/queue.jsonl"


def fill(path, values, seconds="5"):
    p = path / "answers.csv"
    with p.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        lines = list(reader)
        fields = reader.fieldnames
    for line in lines:
        line["answer"], line["basis"], line["evidence_rows"] = values
        if "seconds" in line:
            line["seconds"] = seconds
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(lines)


@pytest.mark.parametrize("conflict", [False, True])
def test_end_to_end(tmp_path, conflict):
    other = dict(X, event_id="c", score="0") if conflict else dict(X, offer_id=None)
    queue = run(tmp_path, [X, other, A])
    root = tmp_path / "demo"
    args = Namespace(
        queue=queue,
        out=root,
        study=root,
        reviewers=["r1", "r2"],
        references=["ref1", "ref2"],
        adjudicator="judge",
        budget_seconds=30,
        baseline="raw",
        seed="one",
    )
    study.prepare(args)
    args.design_sha256 = common.read(root / "design.sha256")
    design = common.read(root / "design.json")
    raw = common.lines(root / "reference_1/evidence.jsonl")[0]
    (anchor,) = raw["triggers"]
    pos = next(
        e["event_row"]
        for e in raw["events"]
        if e["raw_offer_id"] == "x" and e["score"] == "700"
    )
    assert anchor == 2
    correct = (
        ("conflict", "conflicting_score", "0 1 2")
        if conflict
        else ("positive", "verified_creation", f"{pos} 2")
    )
    partial = ("uncertain", "ambiguous_identity", f"{pos} 2")
    for key in design["reference_packets"]:
        fill(root / key, partial if conflict else correct)
    study.adjudicate(args)
    if conflict:
        fill(root / "adjudication", partial)
        with pytest.raises(ValueError, match="counterevidence"):
            study.seal(args)
        fill(root / "adjudication", correct)
    study.seal(args)
    args.gold_sha256 = common.read(root / "gold.sha256")
    args.out = tmp_path / "summary.json"
    with pytest.raises(ValueError):
        study.reveal(args)
    for key in design["packets"]:
        assert all(
            "assistance" not in c for c in common.lines(root / key / "evidence.jsonl")
        )
        fill(root / key, partial)
    study.reveal(args)
    args.allocation_sha256 = common.read(root / "second/allocation.sha256")
    for key, meta in design["packets"].items():
        view = common.lines(root / "second" / key / "evidence.jsonl")[0]
        assert ("assistance" in view) == (meta["arm"] == "assisted")
        fill(root / "second" / key, (correct[0], correct[1], "0 1 2"))
    key = next(iter(design["packets"]))
    fill(root / key, partial, "7")
    with pytest.raises(ValueError, match="initial"):
        study.score(args)
    fill(root / key, partial)
    study.score(args)
    result = common.read(args.out)
    arm = result["arms"]["assisted"]
    assert arm["unsafe_per_assigned"] == 0
    assert (
        arm["correct_referral_applications" if conflict else "resolved_applications"]
        == 2
    )
    assert result["label_reliance"]["initially_correct_retained"] is None
    assert result["label_reliance"]["initially_wrong_corrected"] == 1


@pytest.mark.parametrize("change", [{"source": "B"}, {"version": "2"}])
def test_scoped_copies(tmp_path, change):
    other = dict(X, offer_id="y", score="0", **change)
    queue = run(tmp_path, [X, other, A])
    c = common.lines(queue)[0]
    assert c["assistance"][0]["status"] == "POSITIVE"
    assert sorted(e["source_row"] for e in c["events"]) in ([0, 1, 2], [3, 4, 5])
    raw, _ = human.project(c)
    i = next(e["event_row"] for e in raw["events"] if e["score"] == "700")
    assert not study.problems(
        raw,
        2,
        {"answer": "positive", "basis": "verified_creation", "supports": [[i, 2]]},
    )


def test_malformed_source_fails_closed(tmp_path):
    with pytest.raises(ValueError, match="source"):
        run(tmp_path, [dict(X, source=""), A])


def test_masked_dataset_cannot_discard_source():
    with pytest.raises(ValueError, match="Masked D4"):
        dataset.build(frame("mixed", [dict(X, event_id="x", source="other"), A]))


def test_hidden_counterevidence(tmp_path):
    queue = run(tmp_path, [X, dict(X, score="0", time=None), A])
    case = common.lines(queue)[0]
    assert case["coordinator"]["scope_changes"][0]["prefix"] == "POSITIVE"
    raw, _ = human.project(case)
    cropped = deepcopy(case)
    cropped["events"] = [e for e in case["events"] if e["time"]]
    assert raw == human.project(cropped)[0]
    assert "coordinator" not in human.assisted(raw)
    assert len(raw["events"]) == 2


def test_distinct_assessments_do_not_silently_override():
    rows = [X, record(d4.CREATE, 2, "c", "x", "0"), A]
    for proof in (evidence.assess(rows)[0], evidence.relational(rows)):
        assert proof["status"] == "INSUFFICIENT"
        assert "assessment_selection" in proof["gaps"]
    reason = {
        "answer": "uncertain",
        "basis": "ambiguous_identity",
        "supports": [[0, 2]],
    }
    assert study.problems({"events": rows}, 2, reason)
    assert not study.problems({"events": rows}, 2, dict(reason, supports=[[0, 1, 2]]))


def test_differential():
    records = [
        record(d4.CREATE, 1, e, o, s)
        for e, o, s in product(
            ("x", "e", "a", None), (None, "x", "y"), ("700", "0", None)
        )
    ]
    variants = [
        A,
        dict(A, offer_id=None),
        dict(A, event_id=None),
        dict(A, time=None),
        dict(A, lifecycle=""),
    ]
    n = diff = reason = 0
    for (one, two), anchor in product(
        combinations_with_replacement(records, 2), variants
    ):
        rows = [one, two, anchor]
        kg = evidence.assess(rows)[0]
        db = evidence.relational(rows)
        n += 1
        assert kg["status"] == db["status"]
        reason += kg["gaps"] != db["gaps"]
        if set(kg["witnesses"]) != set(db["witnesses"]):
            diff += 1
            report = evidence.compare(rows)
            assert report["kg"]["sufficient"] and report["sql"]["sufficient"]
            assert (
                report["kg"]["single_row_irredundant"]
                and not report["sql"]["single_row_irredundant"]
            )
    assert (n, diff, reason) == (3330, 27, 269)


@pytest.mark.parametrize(
    "first,second,expected",
    [("x", "y", "conflict"), ("y", "x", "conflict"), ("y", "y", "refer")],
)
def test_mandatory_check(first, second, expected):
    rows = [dict(sim.VIEW[0], score="700"), sim.VIEW[-1]]
    w = sim.World("x", "700", "0", frozenset(sim.ACTIONS))
    docs = {k: w.reply(k) for k in acq.IDENTITY}
    docs[sim.R]["offer_id"] = first
    docs[sim.S]["offer_id"] = second
    result = acq.session(rows, docs, 3, require_crosscheck=True)
    assert (result["stop"], result["cost"]) == (expected, 3)
    assert acq.session(rows, docs, 2, require_crosscheck=True)["stop"] == "budget"


@pytest.mark.parametrize("minute,expected", [(4, "resolved"), (2, "budget")])
def test_anchor_first(minute, expected):
    rows = [X, record(d4.CREATE, minute, "z", "x"), dict(A, time=None)]
    docs = {sim.R: {"event_id": "a", "offer_id": "x", "time": A["time"]}}
    init = acq.session(rows, [], 1, "manual")
    assert init["available"] == [sim.R] and init["next"] == sim.R
    assert init["minimum_planned_cost"] == 1
    result = acq.session(rows, docs, 1)
    assert (result["stop"], result["cost"]) == (expected, 1)
    assert ("creation/z" in result["available"]) == (minute < 3)
    with pytest.raises(ValueError):
        acq.session(rows, [{"request": "creation/z", "document": None}], 1, "manual")


def test_minimax_and_profile():
    profile = limits.source_groups()
    assert profile["v32"] == {"solved": 4, "reads": 12}
    assert profile["profile_checklist"] == {"solved": 8, "reads": 24}
    sim_results = limits.sensitivity()
    assert sim_results["unique_worlds"] == 16
    assert sim_results["arbitrary_joint_worst_expected_shortfall"] == pytest.approx(
        1 / 3
    )
    equal = next(
        p for p in sim_results["scenarios"] if p["rates_quarters"] == [2, 2, 2]
    )
    assert equal["expected"]["independent"]["solved"] == 64
    assert equal["expected"]["independent"]["reads"] > equal["adaptive"]["reads"]
    bound = sim_results["bounds"]
    assert bound["independent"]["max_expected_shortfall_per_128"] == 16
    assert bound["symmetric"]["max_expected_shortfall_per_128"] == 12
    assert bound["independent"]["adaptive_suboptimal"] == 13
    config = {"alternatives": True, "seed": "abc", "model": "independent"}
    with pytest.raises(ValueError):
        acq.session(sim.VIEW, {}, 2, **config)
    result = acq.session(sim.VIEW, [], 3, "manual", **config)
    assert result["next"] == result["allocation"]["first"]
    other = next(k for k in acq.IDENTITY if k != result["next"])
    with pytest.raises(ValueError, match="Off-policy"):
        acq.session(
            sim.VIEW, [{"request": other, "document": None}], 3, "manual", **config
        )


def test_equivalence_and_prior():
    def sample(key, i, j):
        return frame(
            key,
            [
                record(d4.CREATE, 1, i, None, "700"),
                record(d4.CREATE, 1, j, None, "0"),
                record(d4.RETURN, 2, "r", i),
                record(d4.ACCEPT, 3, "a", i),
            ],
        )

    first = sample("first", "x", "y")
    items, design = dataset.build(pd.concat([first, sample("second", "y", "x")]))
    assert len(items) == 1 and design["screened_out"]["duplicate_or_overlap"] == 1
    with pytest.raises(ValueError, match="Insufficient"):
        dataset.build(first, prior=[items[0]["events"]])
    altered = deepcopy(items[0]["events"])
    altered[2]["offer_id"] = "unlinked"
    assert not dataset.equivalent(
        dataset.view_graph(items[0]["events"]), dataset.view_graph(altered)
    )


def test_scoring_replays_and_separates_abstention():
    items, _ = dataset.build(frame("one", [dict(X, event_id="x"), A]))
    ranks = {"create": {d4.CREATE: 1.0}, "support": {d4.RETURN: 1.0}}
    rows = list(benchmark.predictions(items, ranks))
    result = benchmark.score(items, rows, ranks=ranks)
    no = result["ranking"]["all"]["B2"]
    assert no["coverage"] == no["overall_top1"] == 0 and no["conditional_top1"] is None
    rows[0]["masked"]["B2"]["candidates"] = [items[0]["owner"]]
    for supplied in (None, ranks):
        with pytest.raises(ValueError):
            benchmark.score(items, rows, ranks=supplied)
    assert not benchmark.inspect_rows(rows)["verified"]


def test_wrong_advice_retention_is_measurable():
    raw, _ = human.project({"case_id": "case", "events": [X, A]})
    row = {"initial": {"answer": "zero"}, "answer": "zero", "reference": "zero"}
    # Controlled wrong-advice example, separated from the official reference files.
    result = study._reliance({"case": {"assisted": {"results": [row]}}}, {"case": raw})
    assert result["initially_correct_retained"] == 1
    assert result["initially_wrong_corrected"] is None


def test_reproducible_manual_minimax_trial():
    w = sim.World("x", "700", "0", frozenset(sim.ACTIONS))
    opts = {"model": "symmetric", "seed": "predeclared", "alternatives": True}
    docs = {k: w.reply(k) for k in sim.ACTIONS}
    auto = acq.session(sim.VIEW, docs, 3, **opts)
    manual = []
    while True:
        step = acq.session(sim.VIEW, manual, 3, "manual", **opts)
        if not step["next"]:
            break
        k = step["next"]
        manual.append({"request": k, "document": docs[k]})
    assert auto == step and step["stop"] == "resolved"
    assert step["history"][0]["selection_probability"] in (0.25, 0.75)


def test_locked_parent_and_current():
    assert release.previous.check(release.PIN) == release.PIN
    assert release.check()
