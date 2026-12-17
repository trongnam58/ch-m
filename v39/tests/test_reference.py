"""Hand-written answers. No graph, SQL, generated logs or system predictions."""

from itertools import permutations

import pandas as pd
import pytest

from v39.reference import labels


def event(pos, activity, **values):
    return {
        "_position": pos,
        "case:concept:name": "loan",
        "concept:name": activity,
        "EventID": str(pos),
        "time:timestamp": pd.Timestamp("2020-01-01", tz="UTC")
        + pd.Timedelta(pos, "ns"),
        "lifecycle:transition": "complete",
        **values,
    }


def example():
    return [
        event(0, "O_Create Offer", OfferedAmount=20, CreditScore=40, Selected=True),
        event(1, "O_Create Offer", OfferedAmount=60, CreditScore=0, Selected=False),
        event(2, "O_Accepted", OfferID="1"),
        event(3, "A_Pending"),
    ]


def test_exact_chain_and_negative_witnesses():
    # The first offer would incorrectly satisfy both R17 and R19.
    states = {"R14": "SATISFIED", "R17": "VIOLATION", "R19": "VIOLATION"}
    for rows in permutations(example()):
        actual = labels(rows)
        assert set(actual) == set(states)
        for code, status in states.items():
            assert actual[code] == {
                "status": status,
                "n": 1,
                "anchors": [
                    {"anchor": 3, "witness": 1, "path": [3, 2, 1], "status": status}
                ],
            }


def test_snapshot_flags_do_not_choose_owner_or_establish_timing():
    rows = example()
    expected = labels(rows)
    rows[1]["Accepted"] = False
    rows[0]["Accepted"] = True
    assert labels(rows) == expected
    rows[1]["Selected"] = True
    second = labels(rows)
    assert second["R19"]["status"] == "SATISFIED"
    assert second["R19"]["anchors"][0]["path"] == [3, 2, 1]
    for code in ("R14", "R17"):
        assert second[code] == expected[code]


@pytest.mark.parametrize(
    "key,value,code",
    [
        ("OfferedAmount", True, "R14"),
        ("OfferedAmount", float("inf"), "R14"),
        ("OfferedAmount", "3", "R14"),
        ("CreditScore", float("nan"), "R17"),
        ("CreditScore", None, "R17"),
        ("Selected", 1, "R19"),
        ("Selected", "False", "R19"),
        ("Selected", pd.NA, "R19"),
    ],
)
def test_unknown_value_does_not_destroy_chain(key, value, code):
    rows = example()
    rows[1][key] = value
    out = labels(rows)[code]
    assert out["status"] == "UNKNOWN"
    assert out["anchors"][0]["witness"] is None
    assert out["anchors"][0]["path"] == [3, 2, 1]


def test_event_order_is_instant_based_and_prefix_only():
    rows = example()
    expected = labels(rows)
    rows[1]["time:timestamp"] = rows[1]["time:timestamp"].tz_convert("Asia/Tokyo")
    rows.extend(
        [event(4, "O_Accepted", OfferID="0"), event(5, "O_Create Offer", EventID="1")]
    )
    assert labels(rows) == expected
    rows[2]["time:timestamp"] = rows[3]["time:timestamp"]
    assert labels(rows)["R14"]["status"] == "UNKNOWN"
    rows[2]["time:timestamp"] = pd.Timestamp("2020-01-01")
    assert labels(rows)["R17"]["status"] == "UNKNOWN"


def test_ambiguous_or_unconnected_paths():
    rows = example()
    assert {x["status"] for x in labels(rows[:-1]).values()} == {"INACTIVE"}
    assert labels([rows[-1]])["R14"]["anchors"][0]["path"] == [3]
    partial = labels([rows[2], rows[3]])["R14"]
    assert partial["status"] == "UNKNOWN"
    assert partial["anchors"][0]["path"] == [3, 2]
    rows.append(dict(rows[2], EventID="alt", _position=4))
    assert labels(rows)["R19"]["status"] == "UNKNOWN"
    rows[-1]["lifecycle:transition"] = "schedule"
    assert labels(rows)["R14"]["status"] == "SATISFIED"
    rows[3]["OfferID"] = "0"
    assert labels(rows)["R14"]["status"] == "CONFLICT"


def test_copies_group_only_by_id_and_typed_content():
    rows = example()
    duplicate = dict(rows[1], _position=6)
    assert labels([duplicate, *rows]) == labels(rows)
    assert labels([dict(duplicate, Selected=0), *rows])["R14"]["status"] == "CONFLICT"
    duplicate_pending = dict(rows[-1], _position=7)
    assert labels([duplicate_pending, *rows]) == labels(rows)


def test_monotonicity_and_multiple_decisions():
    rows = example()
    rows[1]["time:timestamp"] = rows[2]["time:timestamp"]
    assert labels(rows)["R19"]["status"] == "UNKNOWN"
    rows[1]["time:timestamp"] += pd.Timedelta(1, "ns")
    rows[3]["time:timestamp"] += pd.Timedelta(2, "ns")
    assert labels(rows)["R19"]["status"] == "CONFLICT"
    rows = example() + [event(4, "O_Accepted", OfferID="0"), event(5, "A_Pending")]
    result = labels(rows)["R14"]
    assert result["n"] == 2
    assert [x["status"] for x in result["anchors"]] == ["SATISFIED", "UNKNOWN"]


@pytest.mark.parametrize(
    "patch", [{"case:concept:name": "another"}, {"_position": 1}, {"source": "other"}]
)
def test_mixed_ids_prohibited(patch):
    rows = [dict(r, source="main") for r in example()]
    rows[0].update(patch)
    with pytest.raises(ValueError):
        labels(rows)


@pytest.mark.parametrize(
    "key,value",
    [
        ("case:concept:name", "null"),
        ("source", " "),
        ("version", None),
        ("concept:name", ""),
    ],
)
def test_invalid_namespace_or_activity(key, value):
    with pytest.raises(ValueError):
        labels([dict(r, **{key: value}) for r in example()])


def test_numeric_limits_and_invalid_identity():
    rows = example()
    rows[1]["OfferedAmount"] = 10**400
    assert labels(rows)["R14"]["status"] == "UNKNOWN"
    rows[2]["OfferID"] = "2"
    assert labels(rows)["R14"]["status"] == "CONFLICT"
    rows[2]["OfferID"] = "None"
    assert labels(rows)["R14"]["status"] == "UNKNOWN"


def test_distinct_creation_id_and_pending_id_conflicts():
    rows = example()
    rows[1]["OfferID"] = "0"
    problem = labels(rows)["R17"]["anchors"][0]
    assert problem["status"] == "CONFLICT" and problem["witness"] is None
    assert problem["path"] == [3, 2, 1]
    rows[1].pop("OfferID")
    rows[2]["EventID"] = "3"
    assert labels(rows)["R19"]["status"] == "CONFLICT"


def test_pending_and_acceptance_lifecycle():
    rows = example()
    rows[3]["lifecycle:transition"] = "start"
    assert labels(rows)["R19"]["status"] == "UNKNOWN"
    rows[3]["lifecycle:transition"] = "complete"
    rows[2]["lifecycle:transition"] = "unrecognized"
    assert labels(rows)["R19"]["status"] == "UNKNOWN"
