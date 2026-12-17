"""Synthetic conformance and adversarial checks on the three decision paths."""

import itertools

import pandas as pd
import pytest

from v39 import bridge

ACT = "concept:name"
TIME = "time:timestamp"
LIFE = "lifecycle:transition"
CASE = "case:concept:name"


def row(pos, act, eid, t, owner=None, **fields):
    return {
        "_position": pos,
        CASE: "app",
        ACT: act,
        TIME: pd.Timestamp(t, unit="ns", tz="UTC"),
        LIFE: "complete",
        "EventID": eid,
        "OfferID": owner,
        **fields,
    }


def sample():
    return [
        row(
            94,
            "O_Create Offer",
            "other",
            1,
            OfferedAmount=999.0,
            CreditScore=80.0,
            Selected=False,
            Accepted=True,
        ),
        row(
            37,
            "O_Create Offer",
            "chosen",
            2,
            OfferedAmount=200.0,
            CreditScore=50.0,
            Selected=True,
            Accepted=False,
        ),
        row(41, "O_Accepted", "action", 3, "chosen"),
        row(16, "W_Unrelated", "note", 4),
        row(8, "A_Pending", "decision", 5),
    ]


def check(rows):
    result = bridge.evaluate(rows)
    assert result == bridge.sql(list(reversed(rows)))
    assert tuple(result) == ("R14", "R17", "R19")
    assert all(item["n"] == len(item["anchors"]) for item in result.values())
    return result


def test_only_unique_previous_object_is_witness():
    rows = sample()
    panel = check(rows)
    for outcome in panel.values():
        assert outcome["status"] == "SATISFIED"
        point = outcome["anchors"][0]
        assert (
            point["path"] == [8, 41, 37]
            and point["witness"] == 37
            and point["owner"] == "chosen"
        )
    assert panel["R19"]["anchors"][0]["alerts"] == ["accepted_false_at_creation"]
    for subset in itertools.permutations([0, 1, 2, 4]):
        assert check([rows[i] for i in subset]) == panel


def test_scope_and_masked_identity():
    rows = sample()
    assert all(item["status"] == "INACTIVE" for item in check(rows[:-1]).values())
    rows[2]["OfferID"] = None
    result = check(rows)
    assert all(item["status"] == "UNKNOWN" for item in result.values())
    assert result["R19"]["anchors"][0]["witness"] is None
    rows[2]["OfferID"] = "other"
    result = check(rows)
    assert result["R19"]["status"] == "VIOLATION"
    assert result["R19"]["anchors"][0]["path"] == [8, 41, 94]
    assert "selected_false_at_creation" in result["R19"]["anchors"][0]["alerts"]
    # An internally valid cross-link cannot be repaired from a label or flag.
    assert result["R14"]["anchors"][0]["witness"] == 94


@pytest.mark.parametrize(
    ("field", "code", "value", "status"),
    [
        ("OfferedAmount", "R14", 0, "VIOLATION"),
        ("OfferedAmount", "R14", None, "UNKNOWN"),
        ("OfferedAmount", "R14", float("inf"), "UNKNOWN"),
        ("OfferedAmount", "R14", True, "UNKNOWN"),
        ("CreditScore", "R17", -1, "VIOLATION"),
        ("CreditScore", "R17", "53", "UNKNOWN"),
        ("CreditScore", "R17", pd.NA, "UNKNOWN"),
        ("Selected", "R19", 0, "UNKNOWN"),
        ("Selected", "R19", False, "VIOLATION"),
        ("Selected", "R19", None, "UNKNOWN"),
    ],
)
def test_guard_types_and_isolation(field, code, value, status):
    rows = sample()
    rows[1][field] = value
    panel = check(rows)
    point = panel[code]["anchors"][0]
    assert panel[code]["status"] == status
    assert point["path"] == [8, 41, 37] and point["requests"]
    assert point["witness"] == (37 if status == "VIOLATION" else None)
    assert all(panel[k]["status"] == "SATISFIED" for k in panel if k != code)


@pytest.mark.parametrize(
    ("index", "field", "changed", "status"),
    [
        (4, TIME, pd.NaT, "UNKNOWN"),
        (2, TIME, "2000-01-02", "UNKNOWN"),
        (1, TIME, None, "UNKNOWN"),
        (2, TIME, "1970-01-01T00:00:00.000000005Z", "UNKNOWN"),
        (1, TIME, "1970-01-01T00:00:00.000000003Z", "UNKNOWN"),
        (1, TIME, "1970-01-01T00:00:00.000000004Z", "CONFLICT"),
        (1, LIFE, "schedule", "UNKNOWN"),
        (2, LIFE, "schedule", "UNKNOWN"),
        (4, LIFE, None, "UNKNOWN"),
        (2, "OfferID", "missing", "UNKNOWN"),
        (2, "EventID", None, "UNKNOWN"),
        (1, "EventID", None, "UNKNOWN"),
        (4, "EventID", None, "UNKNOWN"),
        (1, "OfferID", "other", "CONFLICT"),
        (4, "OfferID", "other", "CONFLICT"),
    ],
)
def test_corruption(index, field, changed, status):
    rows = sample()
    rows[index][field] = changed
    for outcome in check(rows).values():
        point = outcome["anchors"][0]
        assert outcome["status"] == status
        assert point["witness"] is None and point["requests"]


def test_duplicate_identity_and_irrelevant_collisions():
    rows = sample()
    clean = check(rows)
    for i in [1, 2, 4]:
        copy = rows[i] | {"_position": 123}
        assert check([copy, *rows]) == clean
        copy["unrelated"] = "distinct record"
        assert all(v["status"] == "CONFLICT" for v in check(rows + [copy]).values())
    assert check(rows + [row(120, "W_Other", "note", 2)]) == clean


def test_only_the_prefix_may_determine_a_decision():
    rows = sample()
    original = check(rows)
    for later in [
        row(99, "O_Accepted", "action", 6, "other"),
        row(99, "O_Accepted", "new", 6, "other"),
        row(99, "O_Create Offer", "chosen", 7),
    ]:
        assert check(rows + [later]) == original
    rows.append(row(99, "O_Accepted", "new", 6, "other"))
    rows.append(row(102, "A_Pending", "second", 7))
    result = check(rows)
    for code, outcome in result.items():
        assert outcome["anchors"][0] == original[code]["anchors"][0]
        assert outcome["anchors"][1]["status"] == "UNKNOWN" and outcome["n"] == 2


def test_no_heuristic_tie_breaking():
    rows = sample()
    for owner in ("chosen", "other"):
        extra = row(99, "O_Accepted", "new", 3, owner)
        assert check(rows + [extra | {LIFE: "schedule"}]) == check(rows)
        for change in (
            {},
            {TIME: pd.NaT},
            {TIME: rows[-1][TIME]},
            {LIFE: "unrecognized"},
        ):
            for outcome in check(rows + [extra | change]).values():
                assert outcome["status"] == "UNKNOWN" and outcome["anchors"][0][
                    "path"
                ] == [8]


@pytest.mark.parametrize(
    "bad", [{CASE: "elsewhere"}, {"source": "x"}, {"version": "v2"}, {"_position": 8}]
)
def test_reject_cross_source_joins(bad):
    rows = sample()
    rows[1].update(bad)
    for run in (bridge.evaluate, bridge.sql):
        with pytest.raises(ValueError):
            run(rows)
