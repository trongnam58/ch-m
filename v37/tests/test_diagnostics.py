import pandas as pd
import pytest

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from v37 import diagnostics, screen, workflow

from .test_regressions import decision, event


def test_two_possible_conclusions_have_witness_assignments():
    rows = [
        event(d4.CREATE, 0, EventID="a"),
        event(d4.CREATE, 1, EventID="b"),
        event("A_Pending", 2),
    ]
    result = decision(rows, "R17")
    assert result["open_world"] == "BASELESS"
    alternative = result["evidence"][0]["completions"]
    assert len(alternative["request_one_at_a_time"]) == 2
    for status in ["SATISFIED", "VIOLATION"]:
        filled = [
            dict(row, CreditScore=int(value))
            for row, value in zip(rows[:2], alternative[status].values(), strict=True)
        ]
        assert decision([*filled, rows[-1]], "R17")["reason"] == status


def test_diagnostics_on_a_closed_synthetic_sample(tmp_path, monkeypatch):
    rows = [
        event(d4.CREATE, 0, EventID="a", CreditScore=1, NumberOfTerms=6),
        event(d4.CREATE, 1, EventID="b", CreditScore=0, NumberOfTerms=6),
        event(wf.SENT, 2, EventID="sent", OfferID="a"),
        event("A_Pending", 3, EventID="p"),
    ]
    frame = pd.DataFrame(rows)
    frame[wf.TIME] = pd.to_datetime(frame[wf.TIME], utc=True)
    path = tmp_path / "mock.parquet"
    frame.to_parquet(path)
    monkeypatch.setattr(d4, "DEV_LOG", path)
    monkeypatch.setitem(common.CONFIG, "dev_sha256", common.digest(path))
    report = diagnostics.diagnostics()
    assert report["R17"]["checks"]["all_masks"] == 4
    assert report["R18_scope"]["sent_events"] == 1
    assert report["R02"]["invalid_strict_witness"] == 0
    assert report["synthetic"]["last_return_hits_on_two_worlds"] == 1
    changes = report["trace_comparison_v36"]["changes"]
    assert {d["rule"] for d in changes} == {"R13", "R14", "R19", "R20", "R21"}
    assert all(
        d["changes"]["reason"] == ["FIELD_ABSENT", "VACUOUS"]
        for d in changes
        if d["rule"] == "R13"
    )


def test_affinity_is_an_optional_local_ranking(monkeypatch):
    def rank(directory, queries, vocab):
        return {
            "proof": [
                {"activity": label, "cosine": i / 5} for i, label in enumerate(vocab)
            ]
        }

    monkeypatch.setattr(workflow.loan_encoder, "rank", rank)
    scores = workflow.rank("offline")
    assert scores["contact_transcript"] == 0.4
    assert workflow.rank(None) == {}


def test_time_order_limit_and_mixed_lifecycle():
    ties = [event("O_Accepted")] + [event("other") for i in range(8)]
    assert decision(ties, "R03")["reason"] == "TIME_TIE_LIMIT"
    calls = [event("W_Call after offers", state="unknown"), event("A_Validating", 1)]
    assert decision(calls, "R12")["reason"] == "LIFECYCLE_UNKNOWN"
    assert (
        decision([*calls, event("W_Call after offers")], "R12")["reason"] == "SATISFIED"
    )
    with pytest.raises(ValueError):
        list(screen.rows(pd.DataFrame([dict(calls[0], **{wf.CASE: " "})])))
