"""Regression oracles written for v8.3, independent of the engine outputs."""

from unittest.mock import patch

import pytest

from v82.samples import row
from v82.tests import test_semantics as regression
from v83 import matched, semantics, sql


class TestKGCompatibility(regression.SemanticChecks):
    check = staticmethod(semantics.evaluate)


class TestSQLCompatibility(regression.SemanticChecks):
    check = staticmethod(sql.evaluate)


@pytest.fixture(params=["kg", "sql"])
def check(request):
    def evaluate(events, code, expected, reason=None, evidence=None):
        result = matched.evaluate(events, request.param)[code]
        assert result["state"] == expected
        if reason:
            assert result["reasons"] == [reason]
        if evidence is not None:
            assert result["evidence"] == evidence
        assert result == matched.evaluate(events[::-1], request.param)[code]
        return result["facets"]["anchors"]

    return evaluate


def test_separate_engines():
    events = [
        row("o", "O_Create Offer", 1, CreditScore=5),
        row("a", "O_Accepted", 2, "o"),
        row("c", "O_Refused", 3, "o"),
        row("p", "A_Pending", 4),
    ]
    with patch.object(semantics, "_Application", side_effect=AssertionError):
        assert matched.evaluate(events, "sql")["R17"]["state"] == "CONFLICT"
    with patch.object(sql, "audit", side_effect=AssertionError):
        assert matched.evaluate(events, "kg")["R17"]["state"] == "CONFLICT"


@pytest.mark.parametrize(
    ("subject", "expected", "reason"),
    [
        ("a", "VIOLATION", "no_recorded_completion"),
        ("b", "SATISFIED", "recorded_completion"),
        (None, "UNKNOWN", "ambiguous_call_owner"),
        ("orphan", "UNKNOWN", "ambiguous_call_owner"),
    ],
)
def test_call_ownership(check, subject, expected, reason):
    events = [
        row("app", "A_Create Application", 0),
        row("a", "O_Create Offer", 1),
        row("b", "O_Create Offer", 2),
        row("c", "W_Call after offers", 3, subject),
        row("end", "A_Validating", 5, "b"),
    ]
    anchor = check(events, "R12", expected, reason)[0]
    if expected == "UNKNOWN":
        assert anchor["call_scope"] == "unresolved"
    events.append(row("d", "W_Call after offers", 4, "b"))
    anchor = check(events, "R12", "SATISFIED", "recorded_completion")[0]
    assert anchor["call_scope"] == "explicit_offer"
    assert anchor["evidence"] == ["app", "b", "c" if subject == "b" else "d", "end"]


def test_call_missing_id_scoped_to_call_time(check):
    events = [
        row("app", "A_Create Application", 0),
        row("a", "O_Create Offer", 1),
        row("c", "W_Call after offers", 2),
        row("b", "O_Create Offer", 3),
        row("end", "A_Validating", 5, "a"),
    ]
    assert check(events, "R12", "SATISFIED")[0]["call_scope"] == "single_possible_offer"
    events[-1]["OfferID"] = "orphan"
    check(events, "R12", "UNKNOWN", "missing_offer")


@pytest.mark.parametrize(
    ("subject", "expected", "reason"),
    [
        (None, "SATISFIED", "recorded_dispatch"),
        ("a", "SATISFIED", "recorded_dispatch"),
        ("b", "VIOLATION", "no_recorded_dispatch_within_14d"),
        ("orphan", "UNKNOWN", "missing_origin"),
    ],
)
def test_dispatch_anchor(check, subject, expected, reason):
    events = [
        row("a", "O_Create Offer", 1),
        row("b", "O_Create Offer", 2),
        row("s", "O_Sent (mail and online)", 3, "a"),
        row("end", "A_Cancelled", 4, subject),
    ]
    anchor = check(events, "R15", expected, reason)[0]
    assert anchor["anchor_scope"] == ("offer" if subject else "application")


@pytest.mark.parametrize(
    ("fraction", "expected"),
    [
        ("000000000", "SATISFIED"),
        ("000000001", "SATISFIED"),
        ("000000002", "VIOLATION"),
    ],
)
def test_dispatch_exact_limit(check, fraction, expected):
    events = [
        row("o", "O_Create Offer", 0),
        row(
            "s",
            "O_Sent (mail and online)",
            1,
            "o",
            **{"time:timestamp": "20200101T000100.000000001Z"},
        ),
        row(
            "a",
            "A_Cancelled",
            2,
            "o",
            **{"time:timestamp": f"2020-01-15T01:01:00.{fraction}+01:00"},
        ),
    ]
    check(events, "R15", expected)


def _pending(score=65):
    return [
        row("o", "O_Create Offer", 1, CreditScore=score),
        row("x", "O_Accepted", 2, "o"),
        row("p", "A_Pending", 4),
    ]


@pytest.mark.parametrize("activity", ["O_Cancelled", "O_Refused"])
@pytest.mark.parametrize(
    ("minute", "owner", "expected", "reason"),
    [
        (3, "o", "CONFLICT", "terminal_conflict"),
        (4, "o", "CONFLICT", "terminal_conflict"),
        (5, "o", "SATISFIED", "positive_score"),
        (None, "o", "UNKNOWN", "unknown_terminal_time"),
        (3, None, "UNKNOWN", "unknown_terminal_owner"),
        (3, "orphan", "UNKNOWN", "unknown_terminal_owner"),
        (5, None, "SATISFIED", "positive_score"),
        (3, "b", "SATISFIED", "positive_score"),
        (None, "b", "SATISFIED", "positive_score"),
    ],
)
def test_terminal_by_anchor(check, activity, minute, owner, expected, reason):
    terminal = row("t", activity, minute or 0, owner)
    if minute is None:
        terminal["time:timestamp"] = None
    events = _pending() + [terminal, row("b", "O_Create Offer", 1)]
    path = ["o", "x", "p"] if expected == "SATISFIED" else ["o", "x", "t", "p"]
    check(events, "R17", expected, reason, path)


def test_terminal_identity_and_priority(check):
    missing = row(None, "O_Cancelled", 3, "o")
    repeated = row("d", "O_Refused", 3, "o")
    unknown = row("z", "O_Cancelled", 3, None)
    check(
        _pending() + [missing], "R17", "UNKNOWN", "unknown_terminal_id", ["o", "x", "p"]
    )
    check(
        _pending() + [repeated, repeated],
        "R17",
        "CONFLICT",
        "duplicate_event_id",
        ["o", "x", "d", "p"],
    )
    check(
        _pending(-4) + [unknown], "R17", "CONFLICT", "negative_score", ["o", "x", "p"]
    )
    check(
        _pending() + [unknown, repeated],
        "R17",
        "CONFLICT",
        "terminal_conflict",
        ["o", "x", "d", "p"],
    )


def test_unusable_other_offer_does_not_suppress_terminal(check):
    terminal = row("t", "O_Refused", 3, "other")
    for other in (
        row("other", "O_Create Offer", 5),
        row("other", "O_Create Offer", 1, "conflicting_parent"),
        row("other", "O_Create Offer", 1, **{"lifecycle:transition": "start"}),
    ):
        check(
            _pending() + [terminal, other], "R17", "UNKNOWN", "unknown_terminal_owner"
        )


def test_independent_anchors(check):
    events = _pending() + [row("q", "A_Pending", 7), row("t", "O_Cancelled", 6, "o")]
    first, last = check(events, "R17", "CONFLICT")
    assert first["state"] == "SATISFIED"
    assert first["evidence"] == ["o", "x", "p"]
    assert last["state"] == "CONFLICT"
    assert last["evidence"] == ["o", "x", "t", "q"]
