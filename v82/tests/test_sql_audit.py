"""Synthetic, independently specified examples for the complementary SQL audit."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from v82 import semantics as sem
from v82 import sql_audit as sql
from v82.workflow import CONFLICT, NO, OFF, UNK, YES

DAY = 86400


def event(name, eid, seconds, owner=None, **attrs):
    start = datetime(2016, 3, 1, tzinfo=UTC)
    return {
        "case:concept:name": "demo",
        "concept:name": name,
        "EventID": eid,
        "OfferID": owner,
        "lifecycle:transition": "complete",
        "time:timestamp": (start + timedelta(seconds=seconds)).isoformat(),
        **attrs,
    }


def root(**fields):
    return event(sem.CREATE, "A", 1, **fields)


def accepted(**fields):
    return [root(**fields), event(sem.ACCEPT, "ok", 3, "A"), event("A_Pending", "p", 4)]


def test_sql_covers_complement_without_calling_graph(monkeypatch):
    from v55 import policy

    def forbidden(*args, **kwargs):
        pytest.fail("SQL must not consult KG decisions")

    monkeypatch.setattr(policy, "assess", forbidden)
    other = {"R05", "R07", "R09", "R12", "R15", "R16", "R17", "R21"}
    results = sql.evaluate([])
    assert set(results) == {f"R{i:02}" for i in range(1, 23)} - other
    assert all(v["state"] == UNK for v in results.values())
    assert not any(v["facets"]["independently_verified"] for v in results.values())
    assert sql.evaluate(accepted(Selected=True))["R19"]["state"] == YES


def test_time_strictness_conditional_and_application_scope():
    app = event(sem.APP, "app", -4, **{"case:ApplicationType": "Limit raise"})
    concept = event("A_Concept", "concept", -3)
    approve = event("A_Accepted", "approve", -2)
    rows = [root(), approve, concept, app]
    outcomes = sql.evaluate(rows)
    for code in ("R01", "R08", "R13"):
        assert outcomes[code]["state"] == YES
    assert set(outcomes["R13"]["evidence"]) == {"app", "approve"}
    app["time:timestamp"] = concept["time:timestamp"]
    app["case:ApplicationType"] = "New credit"
    assert sql.evaluate(rows)["R01"]["state"] == UNK
    assert sql.evaluate(rows)["R13"]["state"] == OFF
    with pytest.raises(ValueError, match="Mixed"):
        sql.evaluate(rows + [app | {"case:concept:name": "another"}])


def test_explicit_counterexamples_and_unknown_absence():
    denied = event("A_Denied", "no", 0)
    cancelled = event("A_Cancelled", "cancel", 1)
    pending = event("A_Pending", "p", 2)
    for code in ("R02", "R10"):
        assert sql.evaluate([denied, cancelled])[code]["state"] == UNK
        assert sql.evaluate([denied, cancelled, pending])[code]["state"] == NO


def test_adjacency_is_only_an_indicator():
    rows = [root(), event("O_Created", "e", 2, "A"), *accepted()[1:]]
    r = sql.evaluate(rows)
    for k in ("R03", "R04"):
        assert r[k]["state"] == UNK
        assert r[k]["facets"]["scope"] == "confirm_adjacency"
        assert "A" in r[k]["evidence"]
    gap = sql.evaluate(rows + [event("W_Call after offers", "other", 2)])
    assert "verify_adjacency" in gap["R04"]["reasons"]


def test_multiple_offers_do_not_cross_assign_amount_or_selection():
    rows = accepted(OfferedAmount=100.0, Selected=True)
    r = sql.evaluate(rows)
    for k in ("R14", "R19"):
        assert r[k]["state"] == YES
        assert set(r[k]["evidence"]) == {"A", "ok", "p"}
        assert r[k]["facets"]["anchors"][0]["owner"] == "A"
    rows += [event(sem.CREATE, "B", 2, OfferedAmount=-1, Selected=False)]
    for k in ("R14", "R19"):
        result = sql.evaluate(rows)[k]
        assert result["state"] == UNK
        assert "B" not in result["evidence"]
    rows[2]["OfferID"] = "B"
    assert sql.evaluate(rows)["R14"]["state"] == CONFLICT


def test_refusal_cited_only_on_the_same_offer():
    rows = accepted() + [event("O_Refused", "ref", 2, "A")]
    r = sql.evaluate(rows)["R06"]
    assert r["state"] == CONFLICT
    assert "ref" in r["evidence"]
    rows[-1]["OfferID"] = "B"
    result = sql.evaluate(rows)["R06"]
    assert result["state"] == UNK
    assert "ref" not in result["evidence"]


def test_cancel_window_is_inclusive_and_respects_open_inventory():
    cancel = event("A_Cancelled", "app", 2)
    close = event("O_Cancelled", "close", 2 + 30 * DAY, "A")
    results = sql.evaluate([root(), cancel, close])
    for k in ("R11", "R22"):
        assert results[k]["state"] == UNK
        assert set(results[k]["evidence"]) == {"app", "A", "close"}
    late = event("O_Cancelled", "late", 3 + 30 * DAY, "A")
    results = sql.evaluate([root(), cancel, late])
    assert "late" in results["R11"]["evidence"]
    assert "late" not in results["R22"]["evidence"]
    closed = [
        root(),
        event(sem.ACCEPT, "taken", 2, "A"),
        event("A_Cancelled", "app", 3),
    ]
    assert sql.evaluate(closed)["R11"]["state"] == OFF


def test_dispatch_guard_needs_correct_origin_and_complete_path():
    send = event(sem.SENT, "sent", 3, "A")
    other = event(sem.CREATE, "B", 2, NumberOfTerms=12)
    assert sql.evaluate([other, send])["R18"]["state"] == UNK
    results = sql.evaluate([root(NumberOfTerms=0), other, send])
    assert results["R18"]["state"] == NO
    assert set(results["R18"]["evidence"]) == {"A", "sent"}
    assert sql.evaluate([root(NumberOfTerms=2), send])["R18"]["state"] == YES
    bad = send | {"lifecycle:transition": "suspend"}
    assert sql.evaluate([root(NumberOfTerms=2), send, bad])["R18"]["state"] == CONFLICT


def test_nonpositive_amount_cost_and_wrong_selected_type():
    bad = accepted(OfferedAmount=0, MonthlyCost=0, Selected="True")
    assert sql.evaluate(bad)["R14"]["state"] == CONFLICT
    assert sql.evaluate(bad)["R19"]["state"] == UNK
    failed = sql.evaluate(accepted(OfferedAmount=-1, MonthlyCost=100, Selected=False))
    assert failed["R14"]["state"] == failed["R19"]["state"] == NO


def test_requested_amount_is_consistent_and_duplicate_values_do_not_collapse():
    field = "case:RequestedAmount"
    app = event(sem.APP, "app", 0, **{field: 20})
    other = event("A_Concept", "z", 1, **{field: 30})
    assert sql.evaluate([app])["R20"]["state"] == YES
    assert sql.evaluate([app | {field: 0}])["R20"]["state"] == UNK
    assert sql.evaluate([app, other, other | {field: 20}])["R20"]["state"] == CONFLICT


def test_audit_exports_counts_not_event_ids():
    rows = accepted(OfferedAmount=100, Selected=True)
    rows[1]["EventID"] = "private-event-id"
    report = sql.audit({"private-case-id": rows})
    assert report["total"]["pairs"] == 14
    assert report["total"]["same_owner"] == 2
    assert "private" not in json.dumps(report, allow_nan=False)
