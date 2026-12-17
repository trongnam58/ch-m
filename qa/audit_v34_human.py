"""Post-lock checks on synthetic BPIC studies only. Run this file explicitly."""

import csv
import runpy

import pytest

from src.loan_v3 import common
from src.loan_v34 import human, study

fixtures = runpy.run_path(str(common.ROOT / "tests/test_v34_regression.py"))
A, X, fill, setup_review, reveal = (
    fixtures[k] for k in ("A", "X", "fill", "setup_review", "reveal")
)
POS = ("positive", "verified_creation", "0 1")
ZERO = ("zero", "verified_creation", "0 1")
OFFICIAL = ("positive", "verified_creation", "0 2")
ALT = ("positive", "verified_creation", "1 2")


def prepare_disputes(folder, score):
    folder.mkdir()
    args, design = setup_review(folder, [dict(X, score=score), A])
    fill(args.study / "reference_1", POS)
    fill(args.study / "reference_2", ZERO)
    study.adjudicate(args)
    return args, design


@pytest.mark.parametrize("packet", ["reference_1", "adjudication"])
def test_wrong_study_csv_rejected_even_if_dispute_text_matches(tmp_path, packet):
    old, first = prepare_disputes(tmp_path / "old", "700")
    new, second = prepare_disputes(tmp_path / "new", "701")
    assert first["study_id"] != second["study_id"]
    assert common.digest(old.study / packet / "evidence.jsonl") != common.digest(
        new.study / packet / "evidence.jsonl"
    )
    fill(old.study / "adjudication", POS)
    study.seal(old)
    assert common.read(old.study / "gold.json")["adjudicated"] == 4
    (new.study / packet / "answers.csv").write_bytes(
        (old.study / packet / "answers.csv").read_bytes()
    )
    with pytest.raises(ValueError):
        study.seal(new)


@pytest.mark.parametrize("initial", [OFFICIAL, ALT])
def test_initial_pending_decisions_are_not_silently_closed(tmp_path, initial):
    args, design = setup_review(tmp_path, [X, dict(X, event_id="c"), A])
    reveal(args, design, OFFICIAL, initial)
    for key in design["packets"]:
        fill(args.study / "second" / key, OFFICIAL)
    study.score(args)
    report = common.read(args.out)
    unresolved = sum(
        entry["initial"]["pending"]
        for pair in report["cases"].values()
        for arm in pair.values()
        for entry in arm["results"]
    )
    assert unresolved == (8 if initial == ALT else 0)
    assert not (report["final"] and unresolved and not report["pending_blind_review"])


def test_finalized_same_candidate_still_pending_in_initial_answers(tmp_path):
    args, design = setup_review(tmp_path, [X, dict(X, event_id="c"), A])
    reveal(args, design, OFFICIAL, ALT)
    for key in design["packets"]:
        fill(args.study / "second" / key, ALT)
    study.score(args)
    packet = (
        args.out.parent / common.read(args.out)["pending_blind_review"]["directory"]
    )
    fill(packet, ALT)
    args.provisional = args.out
    args.provisional_sha256 = common.digest(args.provisional)
    args.review_answers_sha256 = common.digest(packet / "answers.csv")
    args.out = tmp_path / "final.json"
    study.finalize(args)
    report = common.read(args.out)
    assert report["final"] and report["approved_candidates"] == 4
    records = [
        entry
        for pair in report["cases"].values()
        for arm in pair.values()
        for entry in arm["results"]
    ]
    assert len(records) == 8
    assert all(
        r["correct"] and r["initial"]["submitted"] == r["submitted"] for r in records
    )
    assert not any(r["initial"]["pending"] for r in records)


@pytest.mark.parametrize("distinct", [True, False])
def test_distinct_earliest_anchors_vs_exact_copy(distinct):
    anchor = dict(A, source="bank", version="1")
    other = dict(anchor, event_id="a2") if distinct else dict(anchor)
    projected, _ = human.project({"case_id": "demo", "events": [X, anchor, other]})
    assert (projected is None) == distinct


def timeout(folder):
    path = folder / "answers.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    rows[0]["seconds"] = "15"
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_timeout_only_first_pass_still_gets_full_assistance(tmp_path):
    """Characterize study design. No initial label means no reliance opportunity."""
    args, design = setup_review(tmp_path, [X, A])
    for key in design["reference_packets"]:
        fill(args.study / key, POS)
    study.adjudicate(args)
    study.seal(args)
    args.gold_sha256 = common.read(args.study / "gold.sha256")
    for key in design["packets"]:
        timeout(args.study / key)
    study.reveal(args)
    args.allocation_sha256 = common.read(args.study / "second/allocation.sha256")
    for key, packet in design["packets"].items():
        folder = args.study / "second" / key
        if packet["arm"] == "assisted":
            assert all(
                row["assistance"] for row in common.lines(folder / "evidence.jsonl")
            )
        fill(folder, POS)
    study.score(args)
    report = common.read(args.out)
    assert report["arms"]["assisted"]["resolved_applications"] == 4
    assert report["label_reliance"]["answered_correct_advice_opportunities"] == 0
    assert all(
        entry["initial"]["answer"] == "timeout"
        for pair in report["cases"].values()
        for arm in pair.values()
        for entry in arm["results"]
    )
