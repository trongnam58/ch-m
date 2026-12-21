import json
import subprocess
import sys
import zipfile

import pytest

from v82 import release
from v82.integration import evaluate_case
from v82.matched import compare
from v82.samples import fixture, row, smoke
from v82.specs import SUPPORTED, compile_replay, draft
from v82.workflow import (
    CONFLICT,
    NO,
    OFF,
    UNK,
    YES,
    bounded,
    budgets,
    channels,
    schedule,
)


def test_public_example_is_independent(tmp_path):
    assert smoke()["checks"] == 16
    target = tmp_path / "bpic.zip"
    release.package(target)
    with zipfile.ZipFile(target) as z:
        assert set(z.namelist()) == {"v82/" + p for p in release.PUBLIC} | {
            "v82/__main__.py",
            "SHA256SUMS",
            "README.md",
        }
        z.extractall(tmp_path)
    done = subprocess.run(
        [sys.executable, "-B", "-E", "-S", "-m", "v82"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "PASS" in done.stdout
    with pytest.raises(FileExistsError):
        release.package(target)


@pytest.mark.parametrize("code", sorted(SUPPORTED))
def test_review_cannot_publish_or_change_spec(code):
    spec = draft(code)
    reviews = [
        {
            "reviewer": person,
            "decision": "accept",
            "scope_checked": True,
            "exceptions_checked": True,
            "evidence_checked": True,
            "digest": spec["digest"],
        }
        for person in ("P011", "P012")
    ]
    plan = compile_replay(spec, reviews)
    assert plan["production_change"] is False and plan["legal_verdict"] is None
    for candidate, receipts in (
        (spec, reviews[:1]),
        (spec, [reviews[0]] * 2),
        (dict(spec, window_days=400), reviews),
        (spec, [reviews[0], dict(reviews[1], decision="reject")]),
    ):
        with pytest.raises(ValueError):
            compile_replay(candidate, receipts)


@pytest.mark.parametrize(
    ("code", "records"),
    [
        ("R02", [row("d", "A_Denied", 2), row("p", "A_Pending", 3)]),
        ("R10", fixture()),
        (
            "R18",
            [
                row("o", "O_Create Offer", 1, NumberOfTerms=0),
                row("s", "O_Sent (mail and online)", 2, "o"),
            ],
        ),
        ("R21", [row("o", "O_Create Offer", 1, MonthlyCost=0, OfferedAmount=80)]),
    ],
)
def test_direct_witness_and_separate_source_gate(code, records):
    res = evaluate_case(records)
    finding = res["rules"][code]
    assert res["legal_verdict"] is None
    assert finding["decision"] == NO and finding["proof_status"] == "stable_violation"
    assert finding["technical_certificate"] == (None if code == "R21" else NO)
    if code == "R21":
        assert finding["source_check"] == "unverified"


def test_no_evidence_inference_does_not_overwrite_input():
    rows = fixture() + [row("b", "O_Create Offer", 1.5)]
    old = json.dumps(rows)
    choices = [("s", "OfferID", ["o", "b"])]
    run = bounded(rows, choices, lambda data: compare(data)["kg"])
    assert run["rules"]["R05"]["counts"] == {NO: 1, YES: 1}
    assert run["rules"]["R07"]["consensus"] == UNK
    assert bounded(rows, choices, lambda _: pytest.fail(), limit=1)["scope"] == "limit"
    for bad in (
        choices * 2,
        [("s", "OfferID", ["no_origin"])],
        [("c", "MonthlyCost", [1])],
    ):
        with pytest.raises(ValueError):
            bounded(rows, bad, lambda _: pytest.fail())
    assert json.dumps(rows) == old


@pytest.mark.parametrize(
    ("code", "state", "screen"),
    [
        ("R12", UNK, True),
        ("R15", UNK, True),
        ("R15", CONFLICT, False),
        ("R17", UNK, False),
        ("R12", OFF, False),
        ("R12", YES, False),
    ],
)
def test_priority_cannot_make_decisions(code, state, screen):
    record = {
        "decisions": {code: state},
        "details": {code: {"reasons": []}},
        "pending": {code: {"trace_flag": False}},
    }
    ans = channels(record, {code: NO})[code]
    assert ans["screen"] is screen and not ans["flag"]
    assert ans["decision"] == state and ans["legal_verdict"] is None


def test_prices_recomputed_after_rerank():
    q = [
        {
            "case_key": "c",
            "rule": k,
            "rank": n,
            "state": UNK,
            "trace_flag": False,
            "new_cost": 100,
            "tasks": [{"lookup": "duplicate", "cost": n}],
        }
        for n, k in enumerate(("R05", "R12"), 1)
    ]
    signals = {
        "c": {r["rule"]: {"decision": UNK, "screen": r["rule"] == "R12"} for r in q}
    }
    current = schedule(q, signals)
    assert [r["rule"] for r in current] == ["R12", "R05"]
    assert [r["new_cost"] for r in current] == [2, 0]
    assert q[0]["new_cost"] == 100
    assert budgets(current, {"c": {"R05": YES, "R12": NO}})[-1]["technical_V"] == 1
    with pytest.raises(ValueError):
        schedule(q + q, signals)


def test_block_unconfirmed_runs_without_opening_data(monkeypatch):
    monkeypatch.setattr(
        release, "check", lambda *args: pytest.fail("Must reject before loading")
    )
    for split, confirm, replay in [
        ("heldout", False, False),
        ("dev", True, False),
        ("external", False, False),
        ("heldout", True, True),
    ]:
        with pytest.raises(ValueError):
            release.experiment(split, "invalid", confirm, replay=replay)


def test_mixed_cases_and_owner_mismatch():
    with pytest.raises(ValueError):
        compare([*fixture(), dict(fixture()[0], **{"case:concept:name": "different"})])
    rows = [*fixture(), row("b", "O_Create Offer", 1.5)]
    data = [dict(r, OfferID="b") if r["EventID"] == "s" else r for r in rows]
    result = compare(data)
    assert result["kg"] == result["sql"]
    for code in ("R05", "R07", "R09", "R16"):
        assert result["kg"][code]["state"] == NO
    assert result["kg"]["R12"]["facets"]["content"] == UNK
