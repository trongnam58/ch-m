"""Explicit examples only. No classifier, intervention or loaded gold files."""

from itertools import permutations

import pandas as pd
import pytest

from v40.reference import labels

TIME = "time:timestamp"
LIFE = "lifecycle:transition"
SENT = "O_Sent (mail and online)"
ONLINE = "O_Sent (online only)"
CREATE = "O_Create Offer"
DAY = 86400 * 10**9


def row(pos, act, owner=None, **attrs):
    return {
        "_position": pos,
        "EventID": str(pos),
        "OfferID": owner,
        "case:concept:name": "loan",
        "concept:name": act,
        LIFE: "complete",
        TIME: pd.Timestamp(pos, unit="ns", tz="UTC"),
        **attrs,
    }


def test_no_activation_vs_empty_activities():
    assert all(
        v == {"status": "INACTIVE", "n": 0, "anchors": []} for v in labels([]).values()
    )
    only = labels([row(2, "A_Cancelled")])
    assert only["R30"]["status"] == "VIOLATION"
    assert only["R30"]["anchors"][0]["anchor"] is None
    assert only["R11"]["status"] == only["R22"]["status"] == "INACTIVE"
    with pytest.raises(ValueError):
        labels([], "unknown")


def test_unique_pending_bridge_and_other_offer_refusal():
    events = [
        row(1, CREATE),
        row(2, CREATE),
        row(3, "O_Refused", "1"),
        row(4, "O_Accepted", "2"),
        row(5, "A_Pending"),
    ]
    result = labels(list(reversed(events)))
    assert result["R03"]["status"] == "SATISFIED"
    link = result["R03"]["anchors"][0]
    assert link["owner"] == "2" and link["witness"] == 5 and link["path"] == [2, 4, 5]
    refusal = result["R06"]["anchors"][0]
    assert refusal["path"] == [5, 4, 2, 3] and refusal["status"] == "UNKNOWN"
    assert refusal["witness"] is None and refusal["owner"] == "2"
    events[2]["OfferID"] = "2"
    contradiction = labels(events)["R06"]["anchors"][0]
    assert contradiction["status"] == "CONFLICT" and contradiction["witness"] == 3


def test_global_adjacency_and_snapshot():
    events = [row(1, CREATE), row(2, "O_Accepted", "1"), row(4, "A_Pending")]
    expected = labels(events)
    assert expected["R03"]["status"] == "SATISFIED"
    assert expected["R06"]["status"] == "UNKNOWN"
    events[0].update(Selected=False, Accepted=False)
    assert labels(events) == expected
    events.append(row(3, "W_Call after offers"))
    assert labels(events)["R03"]["status"] == "UNKNOWN"
    events.append(row(5, "O_Refused", "1"))
    assert labels(events)["R06"] == expected["R06"]


def test_non_unique_pending_link():
    events = [
        row(0, CREATE),
        row(2, "O_Accepted", "0"),
        row(3, "O_Accepted", "0"),
        row(4, "A_Pending"),
    ]
    assert labels(events)["R03"]["status"] == "UNKNOWN"
    anchor = labels(events)["R06"]["anchors"][0]
    assert anchor["path"] == [4] and anchor["witness"] is None


def test_one_cancel_anchor_per_open_offer():
    events = [
        row(0, CREATE),
        row(1, CREATE),
        row(2, CREATE),
        row(3, "O_Refused", "1"),
        row(4, "A_Cancelled"),
        row(5, "O_Cancelled", "0"),
        row(6, "O_Cancelled", "2"),
        row(7, CREATE),
    ]
    events[5][TIME] = events[4][TIME] + pd.Timedelta(30 * DAY, unit="ns")
    events[6][TIME] = events[5][TIME] + pd.Timedelta(1, unit="ns")
    data = labels(events)
    assert data["R11"]["n"] == 2 and data["R11"]["status"] == "SATISFIED"
    assert [a["path"] for a in data["R11"]["anchors"]] == [[0, 4, 5], [2, 4, 6]]
    first, second = data["R22"]["anchors"]
    assert first["owner"] == "0" and second["owner"] == "2"
    assert first["status"] == "SATISFIED" and second["status"] == "UNKNOWN"
    assert second["path"] == [2, 4] and second["witness"] is None
    assert labels([events[1], events[3], events[4]])["R11"]["status"] == "INACTIVE"


@pytest.mark.parametrize("act", ["O_Refused", "O_Cancelled", "O_Accepted"])
def test_exclude_closed_offer(act):
    rows = [row(1, CREATE), row(2, act, "1"), row(3, "A_Cancelled")]
    result = labels(rows)
    assert result["R11"]["n"] == result["R22"]["n"] == 0


def test_earliest_creation_and_all_admissible_alternatives():
    rows = [
        row(0, CREATE, NumberOfTerms=0),
        row(1, "A_Accepted"),
        row(2, CREATE, NumberOfTerms=3),
        row(3, CREATE, NumberOfTerms=12),
    ]
    for order in permutations(rows):
        data = labels(order)
        a = data["R08"]["anchors"][0]
        assert a["path"] == [1, 2] and a["alternatives"] == [2, 3] and a["owner"] == "2"
        b = data["R30"]["anchors"][0]
        assert b["path"] == [2] and b["alternatives"] == [2, 3] and b["owner"] is None
        assert b["anchor"] is None and b["witness"] == 2
    assert labels(rows[:2])["R08"]["status"] == "VIOLATION"


@pytest.mark.parametrize(
    ("x", "expected"),
    [
        (0, "VIOLATION"),
        (0.1, "SATISFIED"),
        (False, "UNKNOWN"),
        ("15", "UNKNOWN"),
        (float("nan"), "UNKNOWN"),
        (pd.NA, "UNKNOWN"),
    ],
)
def test_numeric_types_and_nonpositive_guards(x, expected):
    result = labels([row(1, CREATE, MonthlyCost=x, NumberOfTerms=x)])
    assert result["R21"]["status"] == result["R30"]["status"] == expected
    if expected == "VIOLATION":
        assert result["R21"]["anchors"][0]["witness"] == 1
        assert result["R30"]["anchors"][0]["witness"] is None


def test_completed_call_window_and_channel():
    events = [
        row(0, CREATE),
        row(1, ONLINE, "0", **{"case:RequestedAmount": 12}),
        row(2, "A_Validating"),
        row(3, "W_Call after offers"),
        row(4, "W_Call incomplete files", **{LIFE: "schedule"}),
        row(5, "W_Call incomplete files"),
    ]
    events[-1][TIME] = events[2][TIME] + pd.Timedelta(30 * DAY, unit="ns")
    result = labels(events)
    assert result["R29"]["status"] == "INACTIVE"
    assert result["R25"]["anchors"][0]["witness"] == 5
    assert labels(events, "either")["R29"]["anchors"][0]["path"] == [0, 1, 3]
    events[5][TIME] += pd.Timedelta(1, unit="ns")
    events[3][LIFE] = "suspend"
    assert labels(events)["R25"]["status"] == "VIOLATION"
    assert labels(events, "either")["R29"]["status"] == "VIOLATION"


def test_amount_guard_is_prefix_only_and_requires_observed_value():
    rows = [row(1, CREATE), row(2, SENT, "1"), row(3, "W_Call after offers")]
    rows[0]["case:RequestedAmount"] = 10
    assert labels(rows)["R29"]["status"] == "UNKNOWN"
    rows[1]["case:RequestedAmount"] = 10
    rows[2]["case:RequestedAmount"] = 1
    assert labels(rows)["R29"]["status"] == "SATISFIED"
    rows[0]["case:RequestedAmount"] = 11
    assert labels(rows)["R29"]["status"] == "CONFLICT"
    for e in rows:
        e["case:RequestedAmount"] = 0
    assert labels(rows)["R29"]["status"] == "INACTIVE"


@pytest.mark.parametrize(
    "patch",
    [
        {"EventID": "0"},
        {"EventID": None},
        {"EventID": "null"},
        {TIME: pd.NaT},
        {TIME: pd.Timestamp("2010-01-01")},
        {TIME: pd.Timestamp(0, unit="ns", tz="UTC")},
        {"case:concept:name": "another"},
        {"source": "other"},
        {"_position": 0},
    ],
)
def test_strict_reference_rejects_invalid_trace(patch):
    rows = [row(0, CREATE), row(1, CREATE)]
    rows[1].update(patch)
    with pytest.raises(ValueError):
        labels(rows)


def test_explicit_foreign_call_cannot_serve_as_proof():
    rows = [
        row(1, CREATE),
        row(2, CREATE),
        row(3, SENT, "1", **{"case:RequestedAmount": 10}),
        row(4, "W_Call after offers", "2"),
    ]
    assert labels(rows)["R29"]["status"] == "VIOLATION"
    rows.append(row(5, "W_Call after offers", **{LIFE: None}))
    assert labels(rows)["R29"]["status"] == "UNKNOWN"
    rows.append(row(6, "W_Call after offers"))
    assert labels(rows)["R29"]["anchors"][0]["alternatives"] == [6]


def test_call_with_unobserved_lifecycle():
    rows = [row(0, "A_Validating"), row(1, "W_Call incomplete files", **{LIFE: None})]
    assert labels(rows)["R25"]["status"] == "UNKNOWN"


@pytest.mark.parametrize("owner", [None, "dangling"])
def test_unknown_closure_can_change_which_offer_is_active(owner):
    rows = [
        row(0, CREATE),
        row(1, "O_Refused", owner),
        row(2, "A_Cancelled"),
        row(3, "O_Cancelled", "0"),
    ]
    data = labels(rows)
    assert data["R11"]["status"] == data["R22"]["status"] == "UNKNOWN"
