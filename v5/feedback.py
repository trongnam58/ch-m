"""Bind a human submission to one authority and one exact external fact.

The digest commits to source and content, not the identity of the reviewer.
A seven-field draft is never a valid submission. Only the offline review form
or an explicitly simulated reviewer can supply its evidence binding.
"""

import math
from collections.abc import Mapping
from decimal import Decimal

from .graph import identifier, key

FACT_KEYS = frozenset(("case", "event", "field", "value", "document"))
DRAFT_KEYS = FACT_KEYS | {"reviewer", "revision"}
REPLY_KEYS = DRAFT_KEYS | {"issuer", "commitment"}
NUMERIC = frozenset(
    (
        "NumberOfTerms",
        "CreditScore",
        "MonthlyCost",
        "OfferedAmount",
        "case:RequestedAmount",
    )
)
MAX_SAFE = 2**53 - 1


def _reference(value):
    if not identifier(value) or value.strip() != value:
        raise ValueError("Missing or noncanonical evidence reference")
    return value


def _number(value):
    """Reject numeric changes caused by parsing or a JavaScript round trip."""
    if type(value) is int:
        if abs(value) > MAX_SAFE:
            raise ValueError("Unsafe integer")
        return value
    if type(value) not in (float, Decimal):
        raise ValueError("Expected JSON number")
    exact = value if type(value) is Decimal else Decimal(str(value))
    if not exact.is_finite() or exact.copy_abs() > MAX_SAFE:
        raise ValueError("Unsafe numeric range")
    numeric = float(exact)
    if not math.isfinite(numeric) or Decimal(str(numeric)) != exact:
        raise ValueError("Cannot round-trip this decimal without losing digits")
    return int(numeric) if numeric.is_integer() else numeric


def normalize_fact(f):
    if not isinstance(f, Mapping) or f.keys() != FACT_KEYS:
        raise ValueError("Invalid evidence fact schema")
    fact = dict(f)
    for name in FACT_KEYS - {"value"}:
        _reference(fact[name])
    field, value = fact["field"], fact["value"]
    if field in NUMERIC:
        fact["value"] = _number(value)
    elif field in ("OfferID", "case:ApplicationType"):
        _reference(value)
    elif field != "Selected" or type(value) is not bool:
        raise ValueError("Invalid evidence field or value type")
    return fact


def bind_fact(source, issuer, f):
    """Pin the individual fact, so unrelated register rows do not invalidate it."""
    return key(
        "BPIC-v5.1-fact", _reference(source), _reference(issuer), normalize_fact(f)
    )


def validate_reply(reply, source, issuer, f):
    if not isinstance(reply, Mapping) or reply.keys() != REPLY_KEYS:
        raise ValueError(
            "Provide a bound reviewer submission. A pending request cannot update evidence"
        )
    for name in REPLY_KEYS - FACT_KEYS:
        _reference(reply[name])
    if reply["reviewer"].casefold() == "auto":
        raise ValueError("Reserved reviewer")
    expected = normalize_fact(f)
    supplied = normalize_fact({k: reply[k] for k in FACT_KEYS})
    if (
        supplied != expected
        or reply["issuer"] != issuer
        or reply["commitment"] != bind_fact(source, issuer, expected)
    ):
        raise ValueError("Reply differs from the independent evidence or its issuer")
    return dict(reply) | expected


def bind_reply(reply, source, issuer, f):
    """For simulations and tests only. Never bind an incoming file implicitly."""
    if not isinstance(reply, Mapping) or reply.keys() != DRAFT_KEYS:
        raise ValueError("Invalid draft")
    bound = dict(reply) | {"issuer": issuer, "commitment": bind_fact(source, issuer, f)}
    return validate_reply(bound, source, issuer, f)
