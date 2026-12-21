"""Exact comparison of cited financial timestamps and independent evidence."""

from datetime import UTC, datetime

import pytest

from v80.core import Case
from v82.tests.test_finance import REGISTRY, sample
from v82.tests.test_semantics import ACCEPTED, APP, PENDING, offer
from v83.finance import assertion, check
from v83.semantics import _stamp


def _fact(**changes):
    return assertion(
        **(
            {
                "application": "case",
                "event": "o",
                "offer": "o",
                "field": "MonthlyCost",
                "as_of": "2023-01-01T00:00:01Z",
                "revision": "r1",
                "currency": "EUR",
                "source": "register",
                "value": 77,
                "allowed_sources": REGISTRY,
            }
            | changes
        )
    )


def _verify(case, *facts, code="R21"):
    return check(case, code, assertions=facts, allowed_sources=REGISTRY)


@pytest.mark.parametrize("digits", range(10))
def test_ns_clock(digits):
    fraction = "123456789"[:digits]
    suffix = "." + fraction if digits else ""
    expected = 1672531201 * 10**9 + int(fraction.ljust(9, "0"))
    for stamp in (f"20230101T000001{suffix}Z", f"2023-01-01T07:00:01{suffix}+07:00"):
        assert _stamp(stamp) == expected
    assert _stamp(datetime(2023, 1, 1, 0, 0, 1, tzinfo=UTC)) == 1672531201 * 10**9


@pytest.mark.parametrize(
    "value",
    [
        "2023-01-01T00:00:01.0000000001Z",
        "20230101T000001.0000000000Z",
        "2023-01-01T00:00:01",
        "2023-01-01T00:00:01+00:60",
        "2023-02-30T00:00:01Z",
        None,
        True,
    ],
)
def test_unsupported_time(value):
    assert _stamp(value) is None
    with pytest.raises(ValueError):
        _fact(as_of=value)
    assert _verify(sample(), _fact() | {"as_of": value}) == "unverified"


def _source(stamp):
    rows = [APP, offer() | {"time:timestamp": stamp}, ACCEPTED, PENDING]
    return Case(
        [r | {"source": "event_log", "version": "r1", "currency": "EUR"} for r in rows]
    )


def test_submicrosecond_difference_never_corroborated():
    compact = "20230101T000001.000000001+00:00"
    extended = "2023-01-01T00:00:01.000000001Z"
    assert _fact(as_of=compact) == _fact(as_of=extended)
    for stamp in (compact, extended):
        assert _verify(sample(), _fact(as_of=stamp)) == "unverified"
        assert _verify(sample(), _fact() | {"as_of": stamp}) == "unverified"
        assert _verify(_source(stamp), _fact()) == "unverified"
        assert _verify(_source(stamp), _fact(as_of=compact)) == "corroborated"
    # Pandas may round an unsupported clock in the frozen graph.
    assert _verify(_source("20230101T000001.0000000001Z"), _fact()) == "unverified"


def test_financial_scope():
    case = sample()
    assert _verify(case, _fact()) == "corroborated"
    assert _verify(case, _fact(), _fact(value=78)) == "conflict"
    assert _verify(case, _fact(source="mirror")) == "unverified"
    assert _verify(sample(currency=None), _fact()) == "unverified"
    assert _verify(Case([APP, offer(), ACCEPTED, PENDING]), _fact()) == "unverified"
    assert _verify(case, _fact(revision="old")) == "unverified"
    assert _verify(case, _fact(offer="x", event="x")) == "unverified"
    assert (
        _verify(case, _fact(field="OfferedAmount", value=1200), code="R14")
        == "corroborated"
    )
    assert (
        _verify(
            case,
            _fact(
                field="case:RequestedAmount",
                value=1500,
                as_of="20230101T000000+0000",
                offer="application",
                event="app",
            ),
            code="R20",
        )
        == "corroborated"
    )
