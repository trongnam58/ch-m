"""Reconcile cited monetary values against records supplied by a custodian.

The caller authenticates both inputs and supplies a separate registry mapping
source IDs to independent provenance families, including the event log itself.
A source name in an event, or a claim that a copy is independent, is insufficient.
This module does not authenticate external systems or make compliance decisions.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from math import isfinite

from .semantics import ACCEPT, APP, CREATE, _stamp
from .workflow import FIELDS, attest_money


def _token(value):
    return (
        isinstance(value, str)
        and value.strip() == value
        and value.casefold() not in {"", "none", "null", "nan", "<na>", "unknown"}
    )


def _time(nanos):
    seconds, ns = divmod(nanos, 10**9)
    dt = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)
    return f"{dt:%Y-%m-%dT%H:%M:%S}.{ns:09d}Z"


def assertion(
    *,
    application,
    offer,
    event,
    field,
    as_of,
    currency,
    revision,
    value,
    source,
    allowed_sources,
):
    """Encode an already authenticated external fact. Never construct it from the log.

    Supply the original application and EventID, the creation EventID for
    offer-scoped fields, and the literal 'application' for case:RequestedAmount.
    as_of is an offset-aware timestamp for the observation, revision is its
    version and currency an explicit three-letter code. The registry supplies
    the source family. Unknown sources or invalid facts raise ValueError.
    """
    if not isinstance(allowed_sources, Mapping) or not _token(source):
        raise ValueError("Missing source registry or identifier")
    family = allowed_sources.get(source)
    stamp = _stamp(as_of)
    if (
        not all(
            _token(x) for x in (application, offer, event, revision, currency, family)
        )
        or stamp is None
        or field not in FIELDS.values()
        or not re.fullmatch("[A-Z]{3}", currency)
        or currency in {"XXX", "UNK", "NAN"}
        or type(value) not in (int, float)
        or not isfinite(value)
        or offer != ("application" if field == FIELDS["R20"] else event)
    ):
        raise ValueError("Invalid monetary assertion")
    return {
        "application": application,
        "offer": offer,
        "event": event,
        "field": field,
        "as_of": _time(stamp),
        "currency": currency,
        "revision": revision,
        "value": value,
        "source": source,
        "family": family,
    }


def _external(items, registry):
    # Ignore unrelated or ill-formed records. Never infer a family from a row.
    facts = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        try:
            obj = assertion(
                allowed_sources=registry,
                **{
                    k: item[k]
                    for k in (
                        "application",
                        "offer",
                        "event",
                        "field",
                        "as_of",
                        "currency",
                        "revision",
                        "value",
                        "source",
                    )
                },
            )
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        if item.get("family", obj["family"]) == obj["family"]:
            facts.append(obj)
    return facts


def _cited(case, code):
    """Require complete, unambiguous activation paths on this graph revision."""
    graph = case.graph
    activity = {"R14": "A_Pending", "R20": APP, "R21": CREATE}[code]
    if case.record["decisions"][code] not in ("SATISFIED", "VIOLATION"):
        return []
    index = {e.uid: e for e in graph.events}
    expected = {e.uid for e in graph.members(activity)}
    result = []
    for path in case.record["details"][code]["citations"]:
        if not path or path[0] not in expected:
            return []
        expected.remove(path[0])
        events = [index.get(uid) for uid in path]
        if any(e is None or graph.issue(e) for e in events):
            return []
        if code == "R14":
            if len(events) != 3:
                return []
            pending, accepted, offer = events
            if (
                accepted.act != ACCEPT
                or offer.act != CREATE
                or accepted.owner != offer.eid
                or pending.owner not in (None, offer.eid)
                or not offer.time < accepted.time < pending.time
            ):
                return []
        elif len(events) != 1:
            return []
        result.append(events[-1])
    return [] if expected else result


def check(case, code, *, assertions=(), allowed_sources=None):
    """Return financial source status for a private v80.core.Case. No mutation.

    Only the values on the cited events are checked. Every citation requires
    matching independent support. Any matched disagreement takes precedence.
    Missing currency, source, version or external records stays unverified.
    A corroborated value does not certify the event log or a legal obligation.
    """
    if code not in FIELDS or not isinstance(allowed_sources, Mapping) or not assertions:
        return "unverified"
    facts = _external(assertions, allowed_sources)
    if not facts:
        return "unverified"
    statuses = []
    for e in _cited(case, code):
        values = e.values
        currencies = [
            values[k]
            for k in ("currency", "Currency", "case:Currency")
            if values.get(k) is not None
        ]
        if not currencies or any(c != currencies[0] for c in currencies):
            statuses.append("unverified")
            continue
        try:
            observation = assertion(
                application=case.graph.case,
                offer="application" if code == "R20" else e.eid,
                event=e.eid,
                field=FIELDS[code],
                as_of=_time(e.time),
                currency=currencies[0],
                revision=values.get("version"),
                value=values.get(FIELDS[code]),
                source=values.get("source"),
                allowed_sources=allowed_sources,
            )
        except (ValueError, TypeError, OverflowError):
            statuses.append("unverified")
            continue
        independent = [
            a
            for a in facts
            if a["family"].casefold() != observation["family"].casefold()
            and a["source"].casefold() != observation["source"].casefold()
        ]
        statuses.append(
            attest_money(observation, independent, allowed_sources=allowed_sources)
        )
    if "conflict" in statuses:
        return "conflict"
    return (
        "corroborated"
        if statuses and all(s == "corroborated" for s in statuses)
        else "unverified"
    )
