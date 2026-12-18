"""Clean-trace specification for nine technical probes, independent of all predictors.

The scorer may use this on the original trace only. All intervals are strict
at the start and inclusive at the end. Some probes deliberately withhold a
binary label when the observed trace cannot resolve the intended object.
"""

from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real

import pandas as pd

_CREATE = "O_Create Offer"
_ACCEPT = "O_Accepted"
_CANCEL = "O_Cancelled"
_TERMINALS = {_ACCEPT, _CANCEL, "O_Refused"}
_DAYS30 = 30 * 86400 * 10**9
_CODES = ("R03", "R06", "R08", "R11", "R21", "R22", "R25", "R29", "R30")


def _id(v):
    if not isinstance(v, str):
        return None
    name = v.strip()
    return None if name.casefold() in {"", "nan", "<na>", "null", "none"} else name


def _number(x):
    if isinstance(x, Real) and not pd.api.types.is_bool(x):
        try:
            if isfinite(x):
                return x
        except OverflowError:
            pass
    return None


@dataclass(frozen=True)
class _Fact:
    pos: int
    eid: str
    offer: str | None
    act: str
    time: int
    lifecycle: str
    amount: Real | None
    terms: Real | None
    cost: Real | None

    @property
    def completed(self):
        return self.lifecycle == "complete"

    @property
    def unknown_completion(self):
        return self.lifecycle not in {
            "complete",
            "schedule",
            "start",
            "suspend",
            "resume",
            "ate_abort",
        }


def _facts(raw):
    source = list(raw)
    for field in ("case:concept:name", "version", "source"):
        if any(field in e for e in source):
            values = {_id(e.get(field)) for e in source}
            if len(values) != 1 or None in values:
                raise ValueError("Expected one clean application and provenance")
    sequence = []
    for row in source:
        act = _id(row.get("concept:name"))
        event_id = _id(row.get("EventID"))
        pos = row.get("_position")
        if (
            not act
            or not event_id
            or not isinstance(pos, Integral)
            or isinstance(pos, bool)
            or not 0 <= pos < 2**63
        ):
            raise ValueError("Unidentified reference event")
        try:
            stamp = pd.Timestamp(row.get("time:timestamp"))
            if pd.isna(stamp) or stamp.tzinfo is None:
                raise ValueError("Unzoned or missing timestamp")
            ns = stamp.value
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Invalid reference timestamp") from exc
        sequence.append(
            _Fact(
                int(pos),
                event_id,
                _id(row.get("OfferID")),
                act,
                ns,
                str(row.get("lifecycle:transition")).strip().lower(),
                _number(row.get("case:RequestedAmount")),
                _number(row.get("NumberOfTerms")),
                _number(row.get("MonthlyCost")),
            )
        )
    if any(
        len({getattr(e, f) for e in sequence}) != len(sequence)
        for f in ("pos", "eid", "time")
    ):
        raise ValueError(
            "Reference events require unique row IDs, event IDs and instants"
        )
    return sorted(sequence, key=lambda e: e.time)


def labels(rows, channel="mail_and_online"):
    """Adjudicate a single clean application, recording all admissible positive witnesses."""
    if channel not in ("mail_and_online", "either"):
        raise ValueError("Unknown delivery channel")
    sends = {"O_Sent (mail and online)"}
    if channel == "either":
        sends.add("O_Sent (online only)")
    events = _facts(rows)
    answers = {k: [] for k in _CODES}
    creates = [r for r in events if r.act == _CREATE]
    origins = {r.eid: r for r in creates if r.completed and r.offer in (None, r.eid)}

    def source(e):
        c = origins.get(e.offer)
        return c if c and e.completed and c.time < e.time else None

    def record(code, actor, status, owner, path, choices=()):
        refs = [x.pos for x in choices]
        answers[code].append(
            {
                "anchor": actor.pos if actor else None,
                "owner": owner,
                "status": status,
                "path": [x.pos for x in path],
                "witness": refs[0] if refs else None,
                "alternatives": refs,
            }
        )

    def response(code, anchor, owner, path, choices, absent="VIOLATION"):
        record(
            code,
            anchor,
            "SATISFIED" if choices else absent,
            owner,
            [*path, *choices[:1]],
            choices,
        )

    def chain(pending):
        prior = [
            r
            for r in events
            if r.act == _ACCEPT and r.completed and r.time < pending.time
        ]
        if (
            not pending.completed
            or len(prior) != 1
            or any(
                r.act == _ACCEPT and r.unknown_completion and r.time < pending.time
                for r in events
            )
        ):
            return None
        child = prior[0]
        creation = source(child)
        if not creation or pending.offer not in (None, creation.eid):
            return None
        return child, creation

    for i, e in enumerate(events):
        before, after = events[:i], events[i + 1 :]
        if e.act == _ACCEPT:
            p = after[0] if after and after[0].act == "A_Pending" else None
            edge = chain(p) if p else None
            if edge and edge[0] == e:
                record("R03", e, "SATISFIED", e.offer, [edge[1], e, p], [p])
            else:
                record("R03", e, "UNKNOWN", e.offer, [e])
        if e.act == "A_Pending":
            edge = chain(e)
            if edge:
                child, creation = edge
                refusals = [r for r in before if r.act == "O_Refused" and source(r)]
                own = [r for r in refusals if r.offer == creation.eid]
                record(
                    "R06",
                    e,
                    "CONFLICT" if own else "UNKNOWN",
                    creation.eid,
                    [e, child, creation, *(own or refusals)],
                    own,
                )
            else:
                record("R06", e, "UNKNOWN", None, [e])
        if e.act == "A_Accepted":
            choices = [r for r in origins.values() if r.time > e.time]
            if e.completed:
                response(
                    "R08",
                    e,
                    choices[0].eid if choices else None,
                    [e],
                    choices,
                    "UNKNOWN" if any(r.act == _CREATE for r in after) else "VIOLATION",
                )
            else:
                record("R08", e, "UNKNOWN", None, [e])
        if e.act == "A_Cancelled":
            for creator in creates:
                if creator.time >= e.time:
                    continue
                owner = creator.eid
                prior = [r for r in before if r.act in _TERMINALS and r.offer == owner]
                if any(source(t) for t in prior):
                    continue
                ambiguous = any(
                    t.act in _TERMINALS and t.offer not in origins for t in before
                )
                future = [
                    r
                    for r in after
                    if r.act == _CANCEL and r.offer == owner and source(r)
                ]
                for code in ("R11", "R22"):
                    matches = [
                        t for t in future if code == "R11" or t.time - e.time <= _DAYS30
                    ]
                    if not e.completed or prior or owner not in origins or ambiguous:
                        matches = []
                    response(code, e, owner, [creator, e], matches, "UNKNOWN")
        if e.act == _CREATE:
            if e.eid not in origins or e.cost is None:
                record("R21", e, "UNKNOWN", e.eid, [e])
            else:
                record(
                    "R21",
                    e,
                    "SATISFIED" if e.cost > 0 else "VIOLATION",
                    e.eid,
                    [e],
                    [e],
                )
        if e.act == "A_Validating":
            calls = [
                r
                for r in after
                if r.act == "W_Call incomplete files" and r.time - e.time <= _DAYS30
            ]
            if e.completed:
                response(
                    "R25",
                    e,
                    None,
                    [e],
                    [t for t in calls if t.completed],
                    "UNKNOWN"
                    if any(t.unknown_completion for t in calls)
                    else "VIOLATION",
                )
            else:
                record("R25", e, "UNKNOWN", None, [e])
        if e.act in sends:
            creator = source(e)
            path = [creator, e] if creator else [e]
            if e.amount is None:
                record("R29", e, "UNKNOWN", e.offer, path)
            elif any(r.amount is not None and r.amount != e.amount for r in before):
                record("R29", e, "CONFLICT", e.offer, path)
            elif e.amount > 0:
                if creator:
                    calls = [
                        r
                        for r in after
                        if r.act == "W_Call after offers" and r.offer in (None, e.offer)
                    ]
                    response(
                        "R29",
                        e,
                        e.offer,
                        path,
                        [t for t in calls if t.completed],
                        "UNKNOWN"
                        if any(t.unknown_completion for t in calls)
                        else "VIOLATION",
                    )
                else:
                    record("R29", e, "UNKNOWN", e.offer, path)

    if events:
        qualifying = [
            r for r in origins.values() if r.terms is not None and r.terms > 0
        ]
        incomplete = any(r.eid not in origins or r.terms is None for r in creates)
        response(
            "R30", None, None, [], qualifying, "UNKNOWN" if incomplete else "VIOLATION"
        )
    result = {}
    for code, anchors in answers.items():
        states = {a["status"] for a in anchors}
        status = next(
            (
                x
                for x in ("CONFLICT", "VIOLATION", "UNKNOWN", "SATISFIED")
                if x in states
            ),
            "INACTIVE",
        )
        result[code] = {"status": status, "n": len(anchors), "anchors": anchors}
    return result
