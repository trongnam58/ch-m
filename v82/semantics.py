"""Independent log-level indicators over application -> offer -> event links.

An observed negative is never a legal decision.  R12 is precedence for *each*
validation and permits a previous call to witness several validations. A
scheduled activity does not prove start, completion or contact with a person.
R15 uses elapsed UTC time. R17 does not interpret a zero score as adverse.
R21 reports universal and existential readings, including conflicting costs.
"""

import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from math import isfinite
from numbers import Real
from typing import NamedTuple

APP = "A_Create Application"
CREATE = "O_Create Offer"
CALL = "W_Call after offers"
SENT = "O_Sent (mail and online)"
ONLINE = "O_Sent (online only)"
ACCEPT = "O_Accepted"
TRIGGERS = {
    "R12": "A_Validating",
    "R15": "A_Cancelled",
    "R17": "A_Pending",
    "R21": CREATE,
}
WINDOW = 14 * 86_400 * 10**9
YES, NO, UNK, BAD, OFF = "SATISFIED", "VIOLATION", "UNKNOWN", "CONFLICT", "INACTIVE"


class Event(NamedTuple):
    eid: str | None
    act: str
    owner: str | None
    life: str
    t: int | None
    score: float | None
    cost: float | None
    amount: float | None


def _identifier(value):
    if isinstance(value, str):
        value = value.strip()
        if value.casefold() not in {"", "none", "null", "nan", "<na>"}:
            return value
    return None


def _number(value):
    if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value):
        return float(value)
    return None


def _stamp(value):
    """Nanoseconds from epoch for offset-aware ISO or datetime/Timestamp inputs."""
    try:
        if isinstance(value, str):
            text = value.strip()
            stamp = datetime.fromisoformat(text)
            match = re.search(r"[T ]\d{2}:\d{2}:\d{2}[.,](\d+)", text)
            if match and len(match[1]) > 9:
                return None
            nanos = int((match[1] + "000000000")[6:9]) if match else 0
        elif isinstance(value, datetime) and value.tzinfo is not None:
            nanos = getattr(value, "nanosecond", 0)
            stamp = datetime.fromisoformat(value.isoformat())
        else:
            return None
        if stamp.utcoffset() is None:
            return None
        elapsed = stamp - datetime(1970, 1, 1, tzinfo=UTC)
        n = (
            (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
        ) * 1000 + nanos
        return n if -(2**63) < n < 2**63 else None
    except (OverflowError, ValueError, TypeError):
        return None


def normalize(rows):
    """Shared input contract for the two engines. Never infer timezone or ID."""
    rows = list(rows)
    for column in ("case:concept:name", "source", "version"):
        if column != "case:concept:name" and not any(column in row for row in rows):
            continue
        values = {_identifier(row.get(column)) for row in rows}
        if None in values or len(values) > 1:
            raise ValueError("Mixed or missing " + column)
    events = []
    for row in rows:
        act = _identifier(row.get("concept:name"))
        if not act:
            raise ValueError("Missing activity")
        events.append(
            Event(
                _identifier(row.get("EventID")),
                act,
                _identifier(row.get("OfferID")),
                (_identifier(row.get("lifecycle:transition")) or "").casefold(),
                _stamp(row.get("time:timestamp")),
                _number(row.get("CreditScore")),
                _number(row.get("MonthlyCost")),
                _number(row.get("OfferedAmount")),
            )
        )
    # Display order only. No temporal predicate uses a row position as a clock.
    return sorted(
        events,
        key=lambda e: (
            e.t is None,
            e.t or 0,
            e.eid or "",
            e.act,
            e.life,
            e.owner or "",
        ),
    )


def packet(anchor, state, reason, path=(), owner=None, **fields):
    """Expose recorded identifiers in path order. Missing IDs are never invented."""
    evidence = list(dict.fromkeys(e.eid for e in (*path, anchor) if e and e.eid))
    return dict(
        anchor=anchor.eid,
        owner=owner,
        state=state,
        reasons=[reason],
        evidence=evidence,
        **fields,
    )


def render(code, anchors, state, **facets):
    """Output projection only. The caller computes all predicates and quantifiers."""
    if code == "R12":
        facets["content"] = UNK
    reasons = sorted({r for item in anchors for r in item["reasons"]})
    evidence = list(dict.fromkeys(e for item in anchors for e in item["evidence"]))
    if not anchors:
        reasons = ["empty_log" if state == UNK else "no_activation"]
    return {
        "state": state,
        "reasons": reasons,
        "evidence": evidence,
        "facets": dict(
            anchors=anchors, source="event_log", independently_verified=False, **facets
        ),
    }


class _Application:
    def __init__(self, events):
        self.activities = defaultdict(list)
        self.origins = {}
        self.count = Counter(e.eid for e in events if e.eid)
        for e in events:
            self.activities[e.act].append(e)
            if e.act == CREATE and e.eid:
                self.origins[e.eid] = e

    def duplicate(self, e):
        return self.count[e.eid] > 1

    def issue(self, e):
        if self.duplicate(e):
            return BAD, "duplicate_event_id"
        if e.act == CREATE and e.owner and e.eid and e.owner != e.eid:
            return BAD, "conflicting_origin"
        if not e.eid or e.t is None or e.life != "complete":
            return UNK, "incomplete_event"
        return None

    def link(self, e):
        origin = self.origins.get(e.owner)
        if not origin:
            return UNK, "missing_origin"
        if issue := self.issue(origin):
            return issue
        if origin.t == e.t:
            return UNK, "tied_origin"
        if origin.t > e.t:
            return BAD, "reversed_origin"
        return None

    def call(self, anchor, done):
        apps = self.activities[APP]
        if len(apps) != 1:
            return done(BAD if apps else UNK, "application_context")
        app = apps[0]
        if issue := self.issue(app):
            return done(*issue)
        if app.t >= anchor.t:
            return done(UNK if app.t == anchor.t else BAD, "application_time")
        offers = [
            o
            for o in self.activities[CREATE]
            if (not anchor.owner or o.eid == anchor.owner)
            and (o.t is None or o.t <= anchor.t)
        ]
        if any(self.duplicate(o) for o in offers):
            return done(BAD, "duplicate_event_id")
        if len(offers) != 1:
            return done(UNK, "ambiguous_offer" if offers else "missing_offer")
        offer = offers[0]
        if issue := self.issue(offer):
            return done(*issue)
        if offer.t <= app.t or offer.t == anchor.t:
            return done(BAD if offer.t < app.t else UNK, "offer_time")
        sends = [
            s
            for act in (SENT, ONLINE)
            for s in self.activities[act]
            if s.owner in (None, offer.eid) and (s.t is None or s.t <= anchor.t)
        ]
        if any(self.duplicate(s) or (s.t is not None and s.t < offer.t) for s in sends):
            return done(BAD, "dispatch_conflict")
        if any(
            not s.owner or self.issue(s) or s.t in (offer.t, anchor.t) for s in sends
        ):
            return done(UNK, "ambiguous_dispatch")
        sent = min(sends, key=lambda s: (s.t, s.eid), default=None)
        floor = (sent or offer).t
        calls = [
            e
            for e in self.activities[CALL]
            if e.owner in (None, offer.eid)
            and (e.t is None or floor <= e.t <= anchor.t)
        ]
        if any(self.duplicate(e) for e in calls):
            return done(BAD, "duplicate_event_id")
        bounded = [
            e for e in calls if e.eid and e.t is not None and floor < e.t < anchor.t
        ]
        phases = {e.life for e in bounded}
        details = {
            "scheduled": "schedule" in phases,
            "started": "start" in phases,
            "completed": "complete" in phases,
            "aborted": "ate_abort" in phases,
        }
        context = (app, offer, sent)
        completed = next((e for e in bounded if e.life == "complete"), None)
        if completed:
            return done(
                YES, "recorded_completion", (*context, completed), offer.eid, **details
            )
        if len(bounded) != len(calls) or phases - {
            "start",
            "schedule",
            "resume",
            "suspend",
            "ate_abort",
        }:
            return done(UNK, "ambiguous_call", context, offer.eid, **details)
        return done(NO, "no_recorded_completion", context, offer.eid, **details)

    def dispatch(self, anchor, done):
        failures = []
        for e in self.activities[SENT]:
            if anchor.owner and e.owner and e.owner != anchor.owner:
                continue
            if e.t is not None and not anchor.t - WINDOW <= e.t <= anchor.t:
                continue
            issue = self.issue(e) or self.link(e)
            if issue:
                failures.append(issue)
            elif e.t == anchor.t:
                failures.append((UNK, "tied_dispatch"))
            else:
                return done(
                    YES, "recorded_dispatch", (self.origins[e.owner], e), e.owner
                )
        if failures:
            return done(*min(failures, key=lambda x: (x[0] != BAD, x[1])))
        return done(NO, "no_recorded_dispatch_within_14d")

    def score(self, anchor, done):
        links = [
            e
            for e in self.activities[ACCEPT]
            if (e.t is None or e.t <= anchor.t)
            and (not anchor.owner or e.owner in (None, anchor.owner))
        ]
        if any(self.duplicate(e) for e in links):
            return done(BAD, "duplicate_event_id")
        if len(links) != 1:
            return done(UNK, "ambiguous_acceptance" if links else "missing_acceptance")
        accepted = links[0]
        if issue := self.issue(accepted) or self.link(accepted):
            return done(*issue)
        if accepted.t == anchor.t:
            return done(UNK, "tied_acceptance")
        offer = self.origins[accepted.owner]
        if any(
            e.owner == offer.eid
            and e.life == "complete"
            and e.t is not None
            and e.t <= anchor.t
            for act in ("O_Refused", "O_Cancelled")
            for e in self.activities[act]
        ):
            return done(BAD, "terminal_conflict")
        if offer.score is None:
            result = UNK, "missing_score"
        elif offer.score < 0:
            result = BAD, "negative_score"
        elif offer.score == 0:
            result = UNK, "unverified_zero_score"
        else:
            result = YES, "positive_score"
        return done(*result, (offer, accepted), offer.eid)

    def evaluate_anchor(self, code, anchor):
        def done(state, reason, path=(), owner=None, **extra):
            if code == "R12":
                extra = {
                    "scheduled": None,
                    "started": None,
                    "completed": None,
                    "aborted": None,
                    "content": UNK,
                } | extra
            if code == "R21":
                extra["cost_indicator"] = state
                owner = anchor.eid
            return packet(anchor, state, reason, path, owner, **extra)

        if issue := self.issue(anchor):
            return done(*issue)
        if code == "R12":
            return self.call(anchor, done)
        if code == "R15":
            return self.dispatch(anchor, done)
        if code == "R17":
            return self.score(anchor, done)
        if anchor.cost is None:
            return done(UNK, "missing_cost")
        if anchor.cost > 0:
            return done(YES, "positive_cost")
        if anchor.amount is not None and anchor.amount <= 0:
            return done(BAD, "joint_nonpositive_amount_cost")
        return done(NO, "recorded_nonpositive_cost")


def evaluate(rows):
    events = normalize(rows)
    graph = _Application(events)
    result = {}
    for code, activity in TRIGGERS.items():
        anchors = [graph.evaluate_anchor(code, e) for e in graph.activities[activity]]
        states = {x["state"] for x in anchors}
        empty = OFF if events else UNK
        state = next((s for s in (BAD, NO, UNK, YES) if s in states), empty)
        facets = {}
        if code == "R21":
            facets["existential_state"] = next(
                (s for s in (YES, BAD, UNK, NO) if s in states), empty
            )
        result[code] = render(code, anchors, state, **facets)
    return result
