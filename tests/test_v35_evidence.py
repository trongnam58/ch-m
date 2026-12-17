"""Independent consistency checks on synthetic evidence from the v3.4 audit."""

import runpy
from argparse import Namespace

import pandas as pd
import pytest

from src.loan_v3 import common, d4
from src.loan_v35 import evidence, human, study, workflow

_helpers = runpy.run_path(str(common.ROOT / "tests/test_v33_integration.py"))
A, X, record, frame = (_helpers[k] for k in ("A", "X", "record", "frame"))
PARTIAL = dict(X, offer_id=None)
SCORED_LATER = record(d4.CREATE, 2, "d", "x", "700")
SCORED_ZERO = dict(X, event_id="c", score="0")


@pytest.fixture(scope="module")
def cases(tmp_path_factory):
    root = tmp_path_factory.mktemp("evidence_audit")
    samples = {
        "unverified_link": [
            dict(X, lifecycle=""),
            PARTIAL,
            dict(PARTIAL, score="0"),
            A,
        ],
        "verified_link": [X, PARTIAL, dict(PARTIAL, score="0"), A],
        "different_dates": [
            dict(X, score=None),
            PARTIAL,
            record(d4.CREATE, 2, "c", "x", "0"),
            A,
        ],
        "same_date_pair": [dict(X, score=None), PARTIAL, SCORED_ZERO, SCORED_LATER, A],
        "incomplete_anchor": [
            dict(X, event_id="x", offer_id="y"),
            dict(A, lifecycle=""),
        ],
        "complete_anchor": [dict(X, event_id="x", offer_id="y"), A],
        "score_gap": [dict(X, score=None), SCORED_ZERO, SCORED_LATER, A],
        "extra_lifecycle_gap": [
            dict(X, score=None),
            SCORED_ZERO,
            SCORED_LATER,
            dict(X, lifecycle=""),
            A,
        ],
    }
    path = root / "cases.parquet"
    pd.concat([frame(k, rows) for k, rows in samples.items()]).to_parquet(
        path, index=False
    )
    workflow.workflow(Namespace(events=path, out=root / "run"))
    return {c["case_id"]: c for c in common.lines(root / "run/review/queue.jsonl")}


def inspect_case(case, answer, basis):
    """Use actual queue and blinded projections, including their distinct row numbers."""
    raw, _ = human.project(case)
    (index,) = raw["triggers"]
    flags = study.problems(
        raw,
        index,
        {
            "answer": answer,
            "basis": basis,
            "supports": [list(range(len(raw["events"])))],
        },
    )
    signals = (
        case["assistance"][0]["status"],
        evidence.relational(case["events"])["status"],
        human.assisted(raw)["assistance"][0]["status"],
    )
    return flags, signals


def test_unverified_link_must_not_justify_a_gold_conflict(cases):
    flags, signals = inspect_case(
        cases["unverified_link"], "conflict", "conflicting_score"
    )
    assert signals == ("INSUFFICIENT",) * 3
    assert flags, "The only link to owner x has unknown lifecycle"


def test_verified_link_can_justify_a_gold_conflict(cases):
    flags, signals = inspect_case(
        cases["verified_link"], "conflict", "conflicting_score"
    )
    assert not flags
    assert signals == ("CONFLICT",) * 3


@pytest.mark.parametrize(
    ("name", "answer", "basis", "expected"),
    [
        ("different_dates", "uncertain", "ambiguous_identity", "INSUFFICIENT"),
        ("same_date_pair", "conflict", "conflicting_score", "CONFLICT"),
    ],
)
def test_unscored_link_still_identifies_the_scored_copy(
    cases, name, answer, basis, expected
):
    flags, signals = inspect_case(cases[name], answer, basis)
    assert not flags
    assert signals == (expected,) * 3


@pytest.mark.parametrize(
    ("name", "expected", "reject"),
    [
        ("incomplete_anchor", "INSUFFICIENT", True),
        ("complete_anchor", "CONFLICT", False),
    ],
)
def test_owner_conflict_cannot_rely_solely_on_unverified_acceptance(
    cases, name, expected, reject
):
    flags, signals = inspect_case(cases[name], "conflict", "conflicting_owner")
    assert (signals, bool(flags)) == ((expected,) * 3, reject)


@pytest.mark.parametrize("name", ["score_gap", "extra_lifecycle_gap"])
def test_minimal_plan_covers_score_and_selection(cases, name):
    p = cases[name]["assistance"][0]
    assert {"assessment_selection", "score"} <= set(p["gaps"])
    assert p["minimal_requests"]
    for plan in p["minimal_requests"]:
        assert {"assessment_history", "original_score"} <= set(plan)


def test_three_creation_grid():
    """Diagnostic consistency on a finite grid of links, partial copies, assessments."""
    from collections import Counter
    from itertools import product

    counts = Counter()
    scores = [None, "700", "0"]
    for life, link_score, copied_score, minute, score, eid, source in product(
        ["", "complete"], scores, scores, [1, 2], ["700", "0"], ["b", "c"], ["A", "B"]
    ):
        rows = [
            dict(X, lifecycle=life, score=link_score, source="A"),
            dict(PARTIAL, score=copied_score, source="A"),
            dict(record(d4.CREATE, minute, eid, "x", score), source=source),
            dict(A, source="A"),
        ]
        kg = evidence.assess(rows)[0]["status"]
        sql = evidence.relational(rows)["status"]
        _, gaps, conflicts, valid, _, _ = study._facts(
            list(map(evidence.normalize, rows)), 3
        )
        ref = (
            "CONFLICT"
            if conflicts
            else "INSUFFICIENT"
            if gaps or not valid
            else next(iter(valid.values())).upper()
        )
        counts[kg, sql, ref] += 1
    assert counts.total() == 288
    differences = {k: n for k, n in counts.items() if len(set(k)) > 1}
    assert not differences, differences


@pytest.mark.parametrize(
    "identity,expected", [("b", "CONFLICT"), ("c", "INSUFFICIENT")]
)
@pytest.mark.parametrize("both_undated", [True, False])
def test_distinct_assessments_without_time(identity, expected, both_undated):
    from src.loan_v35.provenance import coordinator_note

    events = [
        dict(X, time=None if both_undated else X["time"], event_node="one"),
        dict(X, event_id=identity, score="0", time=None, event_node="two"),
        dict(A, event_node="anchor"),
    ]
    answers = evidence.assess(events)
    for proof in (answers[0], evidence.relational(events)):
        assert proof["status"] == expected
        if expected == "INSUFFICIENT":
            assert {"time", "assessment_selection"} <= set(proof["gaps"])
            assert all(
                "assessment_history" in p and len(p) > 1
                for p in proof["minimal_requests"]
            )
    summary = coordinator_note({"events": events, "assistance": answers})
    assert summary["undated_excluded"]
    if not both_undated:
        assert summary["scope_changes"][0]["prefix"] == "POSITIVE"
    raw, _ = human.project({"case_id": "demo", "events": events})
    assert "coordinator" not in raw and all(e["time"] for e in raw["events"])
