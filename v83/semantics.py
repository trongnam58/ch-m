"""v8.3 graph audit. Keep the v8.2 data model and technical quantifiers."""

import re
from datetime import datetime

from v82 import semantics as prior
from v82.finance import _time
from v82.semantics import ACCEPT, BAD, CALL, CREATE, NO, OFF, TRIGGERS, UNK, YES, render

# Restrict the accepted wire format before datetime.fromisoformat, which can
# silently round fractions or accept alternate clocks with different precision.
_ISO = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{8})[T ]"
    r"([0-9]{2})(:?)([0-9]{2})\3([0-9]{2})([.,][0-9]{1,9})?"
    r"(Z|[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])"
)


def _stamp(value):
    """Return UTC nanoseconds for an offset-aware datetime or supported ISO string."""
    if isinstance(value, datetime):
        value = value.isoformat()
    if not isinstance(value, str) or not (m := _ISO.fullmatch(value.strip())):
        return None
    date, hour, _, minute, second, subsec, zone = m.groups()
    # Expand the compact clock so the v8.2 nanosecond parser sees all 9 digits.
    return prior._stamp(f"{date}T{hour}:{minute}:{second}{subsec or ''}{zone}")


def normalize(rows):
    """KG and SQL share normalization only. Invalid clocks remain missing."""

    def canonical(row):
        ns = _stamp(row.get("time:timestamp"))
        return {**row, "time:timestamp": _time(ns) if ns is not None else None}

    return prior.normalize(canonical(row) for row in rows)


class _Application(prior._Application):
    def __init__(self, events):
        super().__init__(events)
        self.terminals = [e for e in events if e.act in ("O_Refused", "O_Cancelled")]

    def evaluate_anchor(self, code, anchor):
        item = super().evaluate_anchor(code, anchor)
        if code in ("R12", "R15", "R17"):
            # An application-scoped trigger may still cite an offer as witness.
            item["anchor_scope"] = "offer" if anchor.owner else "application"
        return item

    def _known_other_offer(self, event):
        origin = self.origins.get(event.owner)
        return (
            origin is not None
            and not self.issue(origin)
            and (event.t is None or origin.t < event.t)
        )

    def call(self, anchor, done):
        def resolve(state, reason, path=(), owner=None, **details):
            if state not in (YES, NO):
                return done(state, reason, path, owner, **details)
            app, offer, sent = path[:3]
            context = (app, offer, sent)
            floor = (sent or offer).t
            uncertain = None
            for event in self.activities[CALL]:
                if not event.eid or event.life != "complete" or event.t is None:
                    continue
                if not floor < event.t < anchor.t:
                    continue
                if event.owner and event.owner != owner:
                    if not self._known_other_offer(event) and uncertain is None:
                        uncertain = event
                    continue
                if event.owner is None and any(
                    o.eid != owner and (o.t is None or o.t <= event.t)
                    for o in self.activities[CREATE]
                ):
                    uncertain = uncertain or event
                    continue
                scope = "explicit_offer" if event.owner else "single_possible_offer"
                return done(
                    YES,
                    "recorded_completion",
                    (*context, event),
                    owner,
                    call_scope=scope,
                    **details,
                )
            if uncertain is not None:
                return done(
                    UNK,
                    "ambiguous_call_owner",
                    (*context, uncertain),
                    owner,
                    call_scope="unresolved",
                    **details,
                )
            return done(state, reason, path, owner, **details)

        return super().call(anchor, resolve)

    def dispatch(self, anchor, done):
        if anchor.owner and (issue := self.link(anchor)):
            return done(*issue)
        return super().dispatch(anchor, done)

    def score(self, anchor, done):
        if anchor.owner and (issue := self.link(anchor)):
            return done(*issue)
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
        path = (offer, accepted)
        # A known contradiction dominates missing facts. Keep the witness
        # that justified this anchor, including an uncertain terminal if any.
        uncertain = None
        duplicate = None
        for event in self.terminals:
            if event.life != "complete" or (event.t is not None and event.t > anchor.t):
                continue
            if event.owner != offer.eid:
                if not self._known_other_offer(event) and uncertain is None:
                    uncertain = (event, "unknown_terminal_owner")
                continue
            if self.duplicate(event):
                duplicate = duplicate or event
            elif not event.eid or event.t is None:
                reason = (
                    "unknown_terminal_id" if not event.eid else "unknown_terminal_time"
                )
                uncertain = uncertain or (event, reason)
            else:
                return done(BAD, "terminal_conflict", (*path, event), offer.eid)
        if duplicate:
            return done(BAD, "duplicate_event_id", (*path, duplicate), offer.eid)
        if offer.score is not None and offer.score < 0:
            return done(BAD, "negative_score", path, offer.eid)
        if uncertain:
            event, reason = uncertain
            return done(UNK, reason, (*path, event), offer.eid)
        if offer.score is None:
            return done(UNK, "missing_score", path, offer.eid)
        if offer.score == 0:
            return done(UNK, "unverified_zero_score", path, offer.eid)
        return done(YES, "positive_score", path, offer.eid)


def audit(events):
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


def evaluate(rows):
    return audit(normalize(rows))
