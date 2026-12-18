"""Synthetic tests for v4 retrospective checks. No reserved traces required."""

import pandas as pd
import pytest

from v40 import rules

ACT = "concept:name"
TIME = "time:timestamp"
LIFE = "lifecycle:transition"
CASE = "case:concept:name"
AMT = "case:RequestedAmount"
DAY = 86400 * 10**9
SENT = "O_Sent (mail and online)"
CONTACT = "W_Call after offers"
FILES = "W_Call incomplete files"


def event(i, act, owner=None, when=None, **attrs):
    data = {
        "_position": i,
        CASE: "app",
        ACT: act,
        TIME: pd.Timestamp(when if when is not None else i, unit="ns", tz="UTC"),
        LIFE: "complete",
        "EventID": f"e{i}",
        "OfferID": owner,
        AMT: 300,
    }
    if act == "O_Create Offer":
        data.update(MonthlyCost=10, NumberOfTerms=3, EventID=owner, OfferID=None)
    return data | attrs


def sample():
    return [
        event(0, "A_Accepted"),
        event(1, "O_Create Offer", "A"),
        event(2, SENT, "A"),
        event(3, CONTACT),
        event(4, "A_Validating"),
        event(5, FILES),
        event(6, "O_Accepted", "A"),
        event(7, "A_Pending"),
        event(8, "O_Create Offer", "B"),
        event(9, "A_Cancelled"),
        event(10, "O_Cancelled", "B"),
    ]


def test_panel_is_scoped_and_deterministic():
    rows = sample()
    result = rules.evaluate(rows)
    assert result == rules.evaluate(list(reversed(rows)))
    assert tuple(result) == (
        "R03",
        "R06",
        "R08",
        "R11",
        "R21",
        "R22",
        "R25",
        "R29",
        "R30",
    )
    expected = {
        "R03": [1, 6, 7],
        "R06": [7, 6, 1],
        "R08": [0, 1],
        "R11": [8, 9, 10],
        "R21": [1],
        "R22": [8, 9, 10],
        "R25": [4, 5],
        "R29": [1, 2, 3],
        "R30": [1],
    }
    for k, p in result.items():
        assert p["status"] == ("UNKNOWN" if k == "R06" else "SATISFIED")
        assert p["n"] == (2 if k == "R21" else 1)
        point = p["anchors"][0]
        assert point["path"] == expected[k]
        assert (
            point["anchor"] is None if k == "R30" else point["anchor"] in point["path"]
        )
        if k != "R06":
            assert point["witness"] == expected[k][-1]


def test_empty_and_unknown_namespace():
    assert all(v["status"] == "INACTIVE" for v in rules.evaluate([]).values())
    with pytest.raises(ValueError):
        rules.evaluate(sample(), "unknown")
    for edit in ({CASE: "other"}, {"source": "X"}, {"version": "v2"}, {"_position": 2}):
        rows = sample()
        rows[0].update(edit)
        with pytest.raises(ValueError):
            rules.evaluate(rows)


def test_explicit_cost_evidence_is_per_offer():
    rows = sample()
    rows[1]["MonthlyCost"] = 0
    rows[8]["NumberOfTerms"] = 0
    p = rules.evaluate(rows)
    assert p["R21"]["status"] == "VIOLATION"
    assert p["R21"]["anchors"][0]["witness"] == 1
    assert p["R30"]["status"] == "SATISFIED"
    rows[1]["NumberOfTerms"] = 0
    assert rules.evaluate(rows)["R30"]["status"] == "VIOLATION"
    for bad in (None, float("nan"), float("inf"), True, "1", []):
        rows[1].update(MonthlyCost=bad, NumberOfTerms=bad)
        panel = rules.evaluate(rows)
        assert panel["R21"]["status"] == panel["R30"]["status"] == "UNKNOWN"


def test_cross_offer_refusal_does_not_trigger_or_certify():
    rows = [
        event(0, "O_Create Offer", "A"),
        event(1, "O_Create Offer", "B"),
        event(2, "O_Refused", "B"),
        event(3, "O_Accepted", "A"),
        event(4, "A_Pending"),
    ]
    r = rules.evaluate(rows)["R06"]["anchors"][0]
    assert (
        r["reason"] == "other_offer_refused"
        and r["status"] == "UNKNOWN"
        and r["path"] == [4, 3, 0, 2]
    )
    assert rules.evaluate(rows + [event(5, "O_Refused", "A")])["R06"]["anchors"][0] == r
    rows[2]["OfferID"] = "A"
    r = rules.evaluate(rows)["R06"]["anchors"][0]
    assert r["status"] == "CONFLICT" and r["witness"] == 2
    for edit in ({TIME: None}, {LIFE: "schedule"}, {"OfferID": None}):
        assert (
            rules.evaluate(rows[:2] + [rows[2] | edit] + rows[3:])["R06"]["status"]
            == "UNKNOWN"
        )


def test_chain_dependency_and_global_adjacency():
    rows = sample()
    assert rules.evaluate(rows)["R03"]["status"] == "SATISFIED"
    rows[7][TIME] = pd.Timestamp(70, unit="ns", tz="UTC")
    assert rules.evaluate(rows)["R03"]["status"] == "UNKNOWN"
    for edit in (
        {TIME: None},
        {TIME: sample()[7][TIME]},
        {TIME: pd.NaT},
        {"OfferID": "B"},
        {LIFE: "schedule"},
    ):
        messy = sample()
        messy[6].update(edit)
        assert rules.evaluate(messy)["R03"]["status"] in ("UNKNOWN", "CONFLICT")
    assert (
        rules.evaluate(sample() + [event(20, "A_Pending", when=7)])["R03"]["status"]
        == "UNKNOWN"
    )
    assert (
        rules.evaluate(sample() + [event(20, "O_Accepted", "A", when=4)])["R03"][
            "status"
        ]
        == "UNKNOWN"
    )


def test_cancelled_application_scopes_and_deadline():
    rows = [
        event(1, "O_Create Offer", "A"),
        event(2, "O_Create Offer", "B"),
        event(3, "A_Cancelled"),
        event(4, "O_Cancelled", "B", when=3 + 30 * DAY),
    ]
    p = rules.evaluate(rows)
    assert p["R22"]["n"] == 2
    assert [(x["owner"], x["status"]) for x in p["R22"]["anchors"]] == [
        ("A", "UNKNOWN"),
        ("B", "SATISFIED"),
    ]
    rows.append(event(5, "O_Cancelled", "A", when=4 + 30 * DAY))
    p = rules.evaluate(rows)
    assert p["R11"]["status"] == "SATISFIED" and p["R22"]["status"] == "UNKNOWN"
    rows = [
        event(1, "O_Create Offer", "A"),
        event(2, "O_Refused", "A"),
        event(3, "A_Cancelled"),
    ]
    assert rules.evaluate(rows)["R11"]["status"] == "INACTIVE"
    rows[1][TIME] = rows[2][TIME]
    assert rules.evaluate(rows)["R11"]["status"] == "UNKNOWN"


def test_request_guard_channel_and_missing_source():
    rows = sample()
    rows[2][ACT] = "O_Sent (online only)"
    assert rules.evaluate(rows)["R29"]["status"] == "INACTIVE"
    assert rules.evaluate(rows, "either")["R29"]["status"] == "SATISFIED"
    for value, result in (
        (None, "UNKNOWN"),
        (True, "UNKNOWN"),
        ("300", "UNKNOWN"),
        (999, "CONFLICT"),
    ):
        rows[2][AMT] = value
        assert rules.evaluate(rows, "either")["R29"]["status"] == result
    rows = [e | {AMT: 0} for e in rows]
    assert rules.evaluate(rows, "either")["R29"]["status"] == "INACTIVE"
    rows = sample()
    rows[2]["OfferID"] = "detached"
    assert rules.evaluate(rows)["R29"]["status"] == "UNKNOWN"


@pytest.mark.parametrize("target,anchor,code", [(3, 2, "R29"), (5, 4, "R25")])
def test_call_is_completed_and_strictly_after_anchor(target, anchor, code):
    rows = sample()
    for state in ("schedule", "start", "resume", "suspend", "ate_abort"):
        rows[target][LIFE] = state
        assert rules.evaluate(rows)[code]["status"] == "VIOLATION"
    rows[target][LIFE] = None
    assert rules.evaluate(rows)[code]["status"] == "UNKNOWN"
    rows = sample()
    rows[target][TIME] = rows[anchor][TIME]
    assert rules.evaluate(rows)[code]["status"] == "UNKNOWN"
    rows[target][TIME] = pd.Timestamp(anchor + 30 * DAY, unit="ns", tz="UTC")
    assert rules.evaluate(rows)[code]["status"] == "SATISFIED"
    rows[target][TIME] += pd.Timedelta(1, unit="ns")
    assert rules.evaluate(rows)[code]["status"] == (
        "VIOLATION" if code == "R25" else "SATISFIED"
    )


@pytest.mark.parametrize("owner", [None, "missing"])
def test_lost_prior_terminal_identity_requires_reconciliation(owner):
    rows = [
        event(0, "O_Create Offer", "A"),
        event(1, "O_Refused", owner),
        event(2, "A_Cancelled"),
        event(3, "O_Cancelled", "A"),
    ]
    for code in ("R11", "R22"):
        point = rules.evaluate(rows)[code]["anchors"][0]
        assert point["status"] == "UNKNOWN"
        assert point["requests"] == ["verify_terminal_owner"]
        assert point["path"] == [0, 2]


def test_contact_with_explicit_wrong_owner_is_not_evidence():
    rows = sample()
    rows[3]["OfferID"] = "B"
    assert rules.evaluate(rows)["R29"]["status"] == "VIOLATION"
    rows[3]["OfferID"] = "A"
    assert rules.evaluate(rows)["R29"]["status"] == "SATISFIED"
    rows[3][TIME] = None
    assert rules.evaluate(rows)["R29"]["status"] == "UNKNOWN"


def test_multiple_closed_offers_are_not_active():
    rows = [
        event(0, "O_Create Offer", "A"),
        event(1, "O_Create Offer", "B"),
        event(2, "O_Cancelled", "A"),
        event(3, "O_Accepted", "B"),
        event(4, "A_Cancelled"),
    ]
    assert rules.evaluate(rows)["R22"]["status"] == "INACTIVE"
    rows[3][TIME] = None
    panel = rules.evaluate(rows)
    assert panel["R11"]["status"] == "UNKNOWN"
    assert panel["R11"]["n"] == 1


def test_creation_identity_and_duplicates():
    rows = sample()
    assert rules.evaluate(rows + [rows[1] | {"_position": 200}]) == rules.evaluate(rows)
    assert (
        rules.evaluate(rows + [rows[1] | {"_position": 200, "MonthlyCost": 0}])["R21"][
            "status"
        ]
        == "CONFLICT"
    )
    lone = rows[:2]
    assert rules.evaluate(lone[:1])["R08"]["status"] == "VIOLATION"
    for edit in ({"EventID": None}, {TIME: None}, {LIFE: "start"}):
        assert rules.evaluate([lone[0], lone[1] | edit])["R08"]["status"] == "UNKNOWN"
    assert (
        rules.evaluate([lone[0], lone[1] | {"OfferID": "other"}])["R08"]["status"]
        == "CONFLICT"
    )
