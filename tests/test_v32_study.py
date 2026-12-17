"""Independent v3.2 reference, time-slicing and scoring regressions. Synthetic only."""

import csv
from copy import deepcopy
from types import SimpleNamespace

import pandas as pd
import pytest

from src.loan_v3 import common, d4
from src.loan_v32 import human, study, workflow


def event(activity, day, eid, oid="x", score=None, life="complete"):
    return {
        "activity": activity,
        "time": f"2016-01-{day:02d}T00:00:00Z" if day else None,
        "lifecycle": life,
        "event_id": eid,
        "raw_offer_id": oid,
        "score": score,
    }


def rows():
    return [event(d4.CREATE, 1, "x", score="700"), event(d4.ACCEPT, 2, "a")]


def issues(events, label, basis, support):
    return study.problems(
        {"events": events},
        len(events) - 1,
        {"answer": label, "basis": basis, "supports": [support]},
    )


@pytest.mark.parametrize(
    "field,reason",
    [
        ("event_id", "missing_identity"),
        ("raw_offer_id", "missing_identity"),
        ("lifecycle", "missing_lifecycle"),
        ("time", "missing_time"),
    ],
)
def test_incomplete_anchor_requires_evidence_for_conflict(field, reason):
    events = rows()
    events[-1][field] = None
    assert issues(events, "conflict", "conflicting_score", [1])
    assert issues(events, "positive", "verified_creation", [0, 1])
    assert not issues(events, "uncertain", reason, [1])


def test_independent_reference_checks_same_sign_counterevidence():
    events = rows()
    assert not issues(events, "positive", "verified_creation", [0, 1])
    assert issues(events, "uncertain", "missing_creation", [1])
    assert issues(events, "zero", "verified_creation", [0, 1])
    events.insert(1, dict(events[0], score="701"))
    assert issues(events, "positive", "verified_creation", [0, 2])
    assert issues(events, "conflict", "conflicting_score", [0, 2])
    assert not issues(events, "conflict", "conflicting_score", [0, 1, 2])
    events[1]["version"] = "new"
    assert issues(events, "conflict", "conflicting_score", [0, 1, 2])
    assert not issues(events, "uncertain", "ambiguous_identity", [0, 1, 2])


def test_creation_evidence_timing_identity_and_lifecycle():
    events = rows()
    events[0].update(score="0", event_id="different")
    assert not issues(events, "zero", "verified_creation", [0, 1])
    events[0]["time"] = events[1]["time"]
    assert issues(events, "zero", "verified_creation", [0, 1])
    assert not issues(events, "uncertain", "ambiguous_order", [0, 1])
    events[0]["event_id"] = "a"
    assert not issues(events, "uncertain", "ambiguous_identity", [0, 1])
    events[0]["lifecycle"] = "start"
    assert not issues(events, "uncertain", "missing_creation", [1])
    assert issues(events, "zero", "verified_creation", [0, 1])


def test_same_prefix_hides_every_future_field(tmp_path):
    case = {"case_id": "test", "events": rows()}
    base, extra = human.project(case)
    assert extra == 0
    extended = deepcopy(case)
    extended["events"] += [
        event("O_Cancelled", 3, "secret", "tail"),
        event(d4.ACCEPT, 4, "secret2", "tail"),
    ]
    extended.update(observations=["tail"], assistance=["tail"], offers=["tail"])
    extended["events"][0]["event_node"] = "tail"
    changed, extra = human.project(extended)
    assert changed == base and extra == 1
    for mode, renderer in [("raw", dict), ("assisted", human.assisted)]:
        first = human.packet(tmp_path / mode / "a", [renderer(base)], "reader")
        second = human.packet(tmp_path / mode / "b", [renderer(changed)], "reader")
        assert first == second
        assert "secret" not in (tmp_path / mode / "b" / "evidence.html").read_text(
            encoding="utf8"
        )
    case["events"][-1]["time"] = None
    assert len(human.project(case)[0]["events"]) == 1


def test_never_merge_different_sources_or_anonymous_occurrences():
    for change in (
        {"source": "other"},
        {"version": "later"},
        {"score": "701"},
        {"event_id": None},
    ):
        es = rows()
        es.insert(1, dict(es[0], **change))
        if change.get("event_id", "x") is None:
            es[0]["event_id"] = None
        case, _ = human.project({"case_id": "case", "events": es})
        assert study._record(case, 0) != study._record(case, 1)


def _prepare(tmp_path, second_id="x"):
    data = []
    for app in ("a", "b"):
        create, accept = rows()
        for e in (
            create,
            dict(create, event_id=second_id),
            accept,
            event("O_Cancelled", 3, "later", "y"),
        ):
            data.append(
                {
                    d4.CASE: app,
                    d4.ACT: e["activity"],
                    d4.TIME: pd.Timestamp(e["time"]),
                    d4.LIFE: e["lifecycle"],
                    "OfferID": e["raw_offer_id"],
                    "EventID": e["event_id"],
                    "CreditScore": e["score"],
                    "case:ApplicationType": "New credit",
                    "Selected": True,
                    "Accepted": False,
                }
            )
    events = tmp_path / "events.parquet"
    pd.DataFrame(data).to_parquet(events, index=False)
    workflow.workflow(SimpleNamespace(events=events, out=tmp_path / "workflow"))
    args = SimpleNamespace(
        queue=tmp_path / "workflow/review/queue.jsonl",
        out=tmp_path / "study",
        reviewers=["r1", "r2"],
        references=["g1", "g2"],
        adjudicator="judge",
        budget_seconds=30,
        baseline="raw",
        seed="test",
    )
    study.prepare(args)
    args.study = args.out
    args.out = tmp_path / "results.json"
    args.design_sha256 = common.read(args.study / "design.sha256")
    return args


def _fill(
    folder, label="positive", support="0 2", basis="verified_creation", seconds="10"
):
    file = folder / "answers.csv"
    with file.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        records = list(reader)
    for row in records:
        row.update(answer=label, evidence_rows=support, basis=basis)
        if "seconds" in row:
            row["seconds"] = seconds
    with file.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def test_consensus_must_be_adjudicated_before_sealing(tmp_path):
    args = _prepare(tmp_path)
    for k in ("reference_1", "reference_2"):
        _fill(args.study / k, "uncertain", "2", "missing_creation")
    study.adjudicate(args)
    disputes = common.read(args.study / "adjudication/disputes.json")["packet"][
        "questions"
    ]
    assert len(disputes) == 2
    _fill(args.study / "adjudication", "uncertain", "2", "missing_creation")
    with pytest.raises(ValueError, match="uncertainty_needs_observable_gap"):
        study.seal(args)
    _fill(args.study / "adjudication")
    study.seal(args)
    assert common.read(args.study / "gold.json")["adjudicated"] == 2


def test_blind_review_for_unlisted_citations_preserves_gold(tmp_path):
    args = _prepare(tmp_path, second_id="y")
    for key in ("reference_1", "reference_2"):
        _fill(args.study / key)
    study.adjudicate(args)
    study.seal(args)
    args.gold_sha256 = common.read(args.study / "gold.sha256")
    design = common.read(args.study / "design.json")
    for key in design["packets"]:
        _fill(args.study / key, support="1 2")
    study.score(args)
    result = common.read(args.out)
    stats = result["arms"]["assisted"]
    assert (
        stats["pending_evidence_reviews"] == 2 and stats["resolved_applications"] == 0
    )
    assert (
        stats["unsafe_per_assigned"] == stats["answer_matches_with_wrong_evidence"] == 0
    )
    assert stats["unsafe_per_assigned_if_all_pending_unsupported"] == 1
    sidecar = args.out.parent / result["pending_blind_review"]["directory"]
    packet = common.read(sidecar / "review.json")
    assert len(packet["questions"]) == 2
    assert all(
        set(q) == {"reader", "case_id", "trigger_row", "candidate"}
        and q["reader"] == "judge"
        for q in packet["questions"]
    )
    assert all("assistance" not in c for c in common.lines(sidecar / "evidence.jsonl"))
    assert common.digest(args.study / "gold.json") == args.gold_sha256


def test_role_scope_and_early_answers(tmp_path):
    args = _prepare(tmp_path)
    args.baseline = "v2"
    with pytest.raises(ValueError, match="baseline raw"):
        study.prepare(args)
    args.baseline = "raw"
    args.adjudicator = "r1"
    with pytest.raises(ValueError, match="distinct roles"):
        study.prepare(args)
    args.adjudicator = "judge"
    _fill(args.study / "reader_1/period_1")
    with pytest.raises(ValueError, match="Seal independent"):
        study.adjudicate(args)


def test_full_study_equivalence_budget_and_untrusted_fields(tmp_path):
    args = _prepare(tmp_path)
    _fill(args.study / "reference_1")
    _fill(args.study / "reference_2", support="1 2")
    study.adjudicate(args)
    study.seal(args)
    assert common.read(args.study / "gold.json")["adjudicated"] == 0
    args.gold_sha256 = common.read(args.study / "gold.sha256")
    design = common.read(args.study / "design.json")
    for k, record in design["packets"].items():
        (case,) = common.lines(args.study / k / "evidence.jsonl")
        assert ("assistance" in case) == (record["arm"] == "assisted")
        assert "observations" not in case and len(case["events"]) == 3
        if record["arm"] == "baseline":
            _fill(args.study / k, "", "", "", "30")
        else:
            _fill(args.study / k, support="1 2")
    key = next(k for k, v in design["packets"].items() if v["arm"] == "assisted")
    for change in ({"seconds": "1__0__"}, {"basis": "unknown"}, {"seconds": "31"}):
        _fill(args.study / key, **change)
        with pytest.raises(ValueError):
            study.score(args)
    _fill(args.study / key, support="1 2")
    study.score(args)
    result = common.read(args.out)
    a, b = result["arms"]["assisted"], result["arms"]["baseline"]
    assert a["resolved_applications"] == a["equivalent_citations"] == 2
    assert (
        a["unsafe_per_assigned"] == 0 and b["unsafe_per_claiming_application"] is None
    )
    assert b["claiming_fraction"] == 0 and b["timeouts"] == b["missed_resolvable"] == 2
    assert a["allocated_seconds"] == b["allocated_seconds"] == 60
    assert a["resolved_per_allocated_hour"] == 120
    assert result["first_period"]["assisted"]["applications"] == 1
    assert result["reviewer_pairs"] == 1 and result["pilot_only"]


@pytest.mark.parametrize(
    "value", ["-3", "1__0__", "nan", "32e-1", "1.0000", "0", " 1", "٠٥"]
)
def test_seconds_are_strict_decimal(value):
    with pytest.raises(ValueError):
        study._seconds(value)
