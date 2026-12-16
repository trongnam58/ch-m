import json
from pathlib import Path

import pandas as pd
import pytest

from scripts import study_loan_offer_review as study
from scripts.audit_loan_art8_pilot import audit
from scripts.run_loan_compliance import main
from scripts.verify_loan_credit_audit import verify
from src.evaluation import loan_compliance as loan
from src.kg.loan_reasoner import credit_screening


def events(score_a, score_b, day_b):
    def event(offer, act, day, eid, score=None):
        return [
            "x",
            offer,
            act,
            pd.Timestamp(f"2017-01-{day:02d}T08:00Z"),
            eid,
            "complete",
            score,
        ]

    return pd.DataFrame(
        [
            event("a", "O_Created", 1, "state-a"),
            event(None, "O_Create Offer", 1, "a", score_a),
            event(None, "O_Create Offer", day_b, "b", score_b),
            event("b", "O_Accepted", 4, "accepted"),
            event(None, "A_Pending", 5, "pending"),
        ],
        columns=[*loan.COLUMNS, "CreditScore"],
    )


@pytest.mark.parametrize(
    "a,b,day,pattern,other",
    [
        (600, 0, 2, "only_zero_recorded", True),
        (0, 600, 2, "positive_recorded", False),
        (600, None, 2, "other_or_unresolved_score", True),
        (600, 600, 4, "order_unresolved", True),
        (600, 600, 5, "no_earlier_creation", True),
    ],
)
def test_exact_offer_counterfactuals(a, b, day, pattern, other):
    (graph,) = loan.iter_evidence_graphs(events(a, b, day), {}, {})
    result = credit_screening(graph, ["a", "b"])
    (hit,) = result["accepted_offers"]["b"]
    assert hit["offer_screen"]["pattern"] == pattern
    assert hit["application_screen"]["pattern"] == "positive_recorded"
    assert hit["positive_witnesses_only_on_other_offers"] is other
    assert all(w["offer_id"] == "b" for w in hit["offer_screen"]["earlier_creations"])
    graph.pop("credit_screening_source")
    assert not credit_screening(graph, ["a", "b"])["available"]


def test_normal_entrypoints_and_reviewer_worklists(tmp_path):
    log = tmp_path / "events.parquet"
    events(650, 0, 2).to_parquet(log)
    kg = Path(__file__).resolve().parents[1] / "data/processed/loan_policy_2008_48.json"
    graph, rules, checked, direct = [
        tmp_path / name for name in ("graph", "rules", "checked", "direct")
    ]
    main(["context", "--events", str(log), "--out", str(graph)])
    main(["rules", "--kg", str(kg), "--clauses", "Art8(1)", "--out", str(rules)])
    base = ["check", "--kg", str(kg), "--rules", str(rules)]
    main([*base, "--events", str(log), "--out", str(direct)])
    main([*base, "--context-graph", str(graph), "--out", str(checked)])
    assert direct.read_bytes() == checked.read_bytes()
    rows = [
        json.loads(line) for line in checked.read_text(encoding="utf8").splitlines()
    ]
    row = next(r for r in rows if r["offer_id"] == "b")
    assert row["status"] == "REVIEW"
    assert row["rule_state"] is None and row["checked_component"] is None
    assert row["reason"] == "unconfirmed_evidence_semantics"
    manifest = json.loads(
        checked.with_suffix(".manifest.json").read_text(encoding="utf8")
    )
    assert manifest["observable_credit_screening"]["events_by_pattern"] == {
        "only_zero_recorded": 1
    }
    assert manifest["reviewer_notifications"][0]["units"] == 2
    (hit,) = row["credit_screening"]["accepted_offer"]
    assert hit["offer_screen"]["pattern"] == "only_zero_recorded"
    assert row["review_tasks"][-1]["event_node"] == "event:accepted"
    assert (
        rows[0]["credit_screening"]["application_pending"][0]["pattern"]
        == "positive_recorded"
    )
    study.write_csv(
        tmp_path / "credit_screening.csv",
        [
            {
                "case_id": "x",
                "offer_id": "b",
                "offers_in_application": 2,
                "accepted_at": hit["trigger"]["timestamp"],
                "witnesses": json.dumps(hit),
            }
        ],
    )
    dest = tmp_path / "study"
    study.prepare(tmp_path, dest, "fixed")
    with pytest.raises(ValueError, match="answer"):
        study.summarize(dest)
    gold = study.read_csv(dest / "reference.csv")
    gold[0].update(reference="flag", basis="synthetic independent reference")
    study.write_csv(dest / "reference.csv", gold)
    for i, verdict in enumerate(("flag", "positive"), 1):
        filename = dest / f"reviewer_{i}.csv"
        form = study.read_csv(filename)
        form[0].update(
            answer=verdict, seconds=str(i * 10), basis="synthetic timed review"
        )
        study.write_csv(filename, form)
    result = study.summarize(dest)["multiple_offers"]
    assert result["median_paired_seconds_offer_minus_application"] == -10
    assert result["application_screen"]["missed_flags_called_positive"] == 1


def test_replay_rejects_fabricated_witness_and_covers_missing_trigger(tmp_path):
    log = tmp_path / "events.parquet"
    events(650, 0, 2).to_parquet(log)
    packet, report = tmp_path / "packet", tmp_path / "audit"
    kg = Path(__file__).resolve().parents[1] / "data/processed/loan_policy_2008_48.json"
    main(
        [
            "annotation",
            "--events",
            str(log),
            "--size",
            "1",
            "--kg",
            str(kg),
            "--clauses",
            "Art8(1)",
            "--out",
            str(packet),
        ]
    )
    audit(packet, report)
    assert verify(packet, report)["acceptance_events_checked"] == 1
    path = report / "credit_screening.csv"
    rows = study.read_csv(path)
    row = next(r for r in rows if r["witnesses"])
    hit = json.loads(row["witnesses"])
    hit["offer_screen"]["earlier_creations"][0]["event_node"] = "event:state-a"
    row["witnesses"] = json.dumps(hit)
    study.write_csv(path, rows)
    with pytest.raises(ValueError, match="event citation"):
        verify(packet, report)


def test_conflicting_identifiers_and_multiple_acceptances():
    frame = events(650, 0, 2)
    frame.loc[1, loan.OFFER] = "b"  # creation ID says a but native OfferID says b
    frame = pd.concat([frame, frame.iloc[[3]]], ignore_index=True)
    (graph,) = loan.iter_evidence_graphs(frame, {}, {})
    hits = credit_screening(graph, ["a", "b"])["accepted_offers"]["b"]
    assert len({h["trigger"]["event_node"] for h in hits}) == 2
    for hit in hits:
        assert hit["offer_screen"]["pattern"] == "only_zero_recorded"
        assert not hit["positive_witnesses_only_on_other_offers"]
        assert (
            hit["application_screen"]["earlier_creations"][0]["link_basis"]
            == "conflicting_identifiers"
        )
