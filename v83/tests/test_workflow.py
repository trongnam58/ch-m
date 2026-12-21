import csv
from io import StringIO

import pytest

from v82.samples import fixture, row
from v83 import integration as bridge


@pytest.mark.parametrize(
    ("code", "trigger"), [("R12", "A_Validating"), ("R15", "A_Cancelled")]
)
def test_opposite_decisions_go_to_review(code, trigger):
    rows = [
        row("a", "A_Create Application", 0),
        row("o", "O_Create Offer", 1),
        row("p", "O_Create Offer", 2),
        row("s", "O_Sent (mail and online)", 3, "o"),
        row("c", "W_Call after offers", 4, "o"),
        row("v", trigger, 5, "p"),
    ]
    item = bridge.evaluate_case(rows)["rules"][code]
    assert item["decision"] == "SATISFIED"
    assert item["observation"]["state"] == "VIOLATION" and item["sql_agrees"]
    assert "opposite_results" in item["review_reasons"] and item["reconcile"]
    assert not item["technical_certificate"] and item["requests"]


@pytest.mark.parametrize(
    ("rows", "code", "ids"),
    [
        ([row("d", "A_Denied", 0), row("p", "A_Pending", 1)], "R02", {"d", "p"}),
        (
            fixture(),
            "R10",
            {
                "confirm",
                "pending",
                "end",
                "cancel",
                "accept",
                "o",
                "c",
                "app",
                "s",
                "call",
            },
        ),
    ],
)
def test_witnesses(rows, code, ids):
    obj = bridge.evaluate_case(rows)
    assert obj["revision"] and obj["legal_verdict"] is None
    item = obj["rules"][code]
    assert item["technical_certificate"] == "VIOLATION"
    assert len(item["proof"]) == 2 and {e["event"] for e in item["proof"]} <= ids


def test_missing_source_not_counted_as_paid():
    case = bridge.evaluate_case(fixture())
    item = case["rules"]["R20"]
    assert item["proof"] and item["technical_certificate"] is None
    assert item["reconcile"] and "source_unverified" in item["review_reasons"]
    assert "blocked_missing_provenance" in {t.get("status") for t in item["requests"]}
    work = {"x": {"rules": {"R20": item}}}
    queue = list(csv.DictReader(StringIO(bridge.review_csv(work, []))))
    assert len(queue) == 1 and not queue[0]["lookup_cost"]
    assert queue[0]["source_status"] == "blocked_missing_provenance"


def test_paid_queue_does_not_serve_empty_tasks():
    with pytest.raises(ValueError, match="empty"):
        bridge._priced([{"tasks": []}], {}, {})


def test_secondary_engine_can_veto_certificate(monkeypatch):
    audit = bridge.sql_audit.evaluate

    def conflict(rows):
        data = audit(rows)
        data["R02"]["state"] = "UNKNOWN"
        return data

    monkeypatch.setattr(bridge.sql_audit, "evaluate", conflict)
    r = bridge.evaluate_case([row("d", "A_Denied", 0), row("p", "A_Pending", 1)])[
        "rules"
    ]["R02"]
    assert r["proof"] and not r["technical_certificate"]
    assert "engine_disagreement" in r["review_reasons"]


def test_no_identity_is_an_api_error():
    with pytest.raises(ValueError, match="identified"):
        bridge.evaluate_case([])
