"""Rules as data, and one small engine that runs them.

The model never writes code. A drafted norm becomes a `Rule`: one of three operators on activity
sets, with every choice the law leaves open as a field of its own, so another reading of the law is
another value of a field (assume.py). The engine is written apart from the SQL of v9.0 and has to
agree with it on every control both can express.

BEFORE      each trigger needs the other events before it
AFTER       each trigger needs the other events after it, within the period if there is one
NOT_WITHIN  a trigger may not follow the other event within the period

A step no activity shows leaves its group out: the trigger alone then calls for the document. With
`field`, the evidence is a value on the record that created the offer, not the record itself.
"""

from collections.abc import Mapping, Sequence
from itertools import product
from typing import NamedTuple

import pandas as pd

from lawkg import capability, readings, verify
from v90.core.graph import ACT, CREATE, DAY, LIFE, TIME, catalog, identifier
from v90.core.sql import NO, OFF, UNK, YES, timestamp

from . import intake

BEFORE, AFTER, NOT_WITHIN = "before", "after", "not within"
COMPLETE, BEGUN = "complete", "begun"


class Rule(NamedTuple):
    id: str
    op: str
    trigger: tuple[str, ...]
    needed: tuple[tuple[str, ...], ...]  # every group must occur; one activity of it is enough
    within: tuple[int, str] | None = None
    same_offer: bool = False
    counts: str = COMPLETE  # or BEGUN: work that was opened already counts
    every: bool = True  # each trigger is checked, or only the first
    ties: bool = False  # does an event at the same instant count as before or after
    calendar: bool = False  # days of the calendar, or periods of 24 hours
    gaps: tuple[str, ...] = ()  # what these activities do not prove
    condition: str = ""
    field: str = ""  # of the offer's creation; it has to hold a number above zero
    blank: bool = False  # zero in that field means that nobody filled it in
    open_end: bool = False  # a log that stops before the period does proves nothing yet
    ban: bool = False  # the law forbids the trigger too early; it orders nobody to do it

    @property
    def activities(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*self.trigger, *(a for g in self.needed for a in g))))


class Instance(NamedTuple):
    """One trigger and what became of it."""

    event: str | None
    offer: str | None
    verdict: str
    missing: tuple[str, ...]  # the group that is not on record


def is_offer(activity: str) -> bool:
    return activity.startswith("O_")


def offer(row: Mapping) -> str | None:
    return identifier(row.get("EventID") if row[ACT] == CREATE else row.get("OfferID"))


def _done(rule: Rule, row: Mapping) -> bool:
    state = (identifier(row.get(LIFE)) or "").lower()
    return state == "complete" or (
        rule.counts == BEGUN and row[ACT].startswith("W_") and state in readings.STARTED
    )


def _inside(rule: Rule, first: int, last: int) -> bool:
    if rule.within is None:
        return True
    n, unit = rule.within
    if not rule.calendar:
        return last - first <= n * DAY
    a, b = (
        pd.Timestamp(t, tz="UTC").tz_convert(readings.ZONE).tz_localize(None).normalize()
        for t in (first, last)
    )
    return b <= a + pd.DateOffset(**{f"{unit}s": n})


def _relation(rule: Rule, x: int, y: int) -> bool:
    """Is y on the right side of the trigger x, and in time?"""
    first, last = (x, y) if rule.op == AFTER else (y, x)
    return (first < last or (rule.ties and first == last)) and _inside(rule, first, last)


def _created(rows: Sequence[Mapping], name: str | None) -> list[int]:
    """When this offer was made, once for each completed record of it."""
    return [
        t for r in rows
        if name and r[ACT] == CREATE and identifier(r.get("EventID")) == name
        and str(r.get(LIFE)).lower() == "complete" and (t := timestamp(r.get(TIME))) is not None
    ]  # fmt: skip


def _filled(rule: Rule, row: Mapping) -> bool | None:
    """Does the record show the value the rule needs? None when it does not say."""
    if not rule.field:
        return True
    value = intake.number(row.get(rule.field))
    if value is None or (value == 0 and rule.blank):
        return None
    return value > 0


def _known_offer(rows: Sequence[Mapping], name: str | None, t: int) -> bool:
    """An offer counts as identified when exactly one completed creation of it came first."""
    return sum(u <= t for u in _created(rows, name)) == 1


def _group(rule: Rule, rows: Sequence[Mapping], group: tuple, x: Mapping, t: int) -> bool | None:
    """Did an activity of the group happen where it should? None when the log cannot say.

    Stricter than the SQL of v9.0 in two places: a record without its offer may be the missing one,
    and a record dated before its offer was made has a wrong time.
    """
    scoped, unclear = rule.same_offer and is_offer(x[ACT]), False
    for y in rows:
        if y[ACT] not in group or y is x:
            continue
        own = offer(y) if scoped and is_offer(y[ACT]) else offer(x)
        if own not in (offer(x), None):
            continue
        u = timestamp(y.get(TIME))
        if u is not None and _relation(rule, t, u):
            sound = own is not None or not scoped
            early = scoped and is_offer(y[ACT]) and any(u < c for c in _created(rows, own))
            filled = _filled(rule, y)
            if filled and _done(rule, y) and sound and not early:
                return True
            unclear |= filled is not False
        unclear |= u is None or (u == t and not rule.ties)
    return None if unclear else False


def _instance(rule: Rule, rows: Sequence[Mapping], x: Mapping) -> Instance:
    name, t = offer(x) if is_offer(x[ACT]) else None, timestamp(x.get(TIME))
    event = identifier(x.get("EventID"))
    scoped = rule.same_offer and is_offer(x[ACT])
    if t is None or not _done(rule, x) or (scoped and not _known_offer(rows, name, t)):
        return Instance(event, name, UNK, ())
    found = [(_group(rule, rows, g, x, t), g) for g in rule.needed]
    if rule.op == NOT_WITHIN:
        states = {s for s, _ in found}
        return Instance(event, name, NO if True in states else UNK if None in states else YES, ())
    absent = next((g for s, g in found if s is False), ())
    if absent and rule.open_end and _still_running(rule, rows, t):
        return Instance(event, name, UNK, absent)
    return Instance(event, name, NO if absent else UNK if any(s is None for s, _ in found) else YES, absent)


def _still_running(rule: Rule, rows: Sequence[Mapping], t: int) -> bool:
    """Does the log end before the period that began at t?"""
    last = max((u for r in rows if (u := timestamp(r.get(TIME))) is not None), default=t)
    return rule.within is not None and _inside(rule, t, last)


def deadlines(rule: Rule, rows: Sequence[Mapping]) -> list[str]:
    """The last days, as 2016-03-31, of periods this log ends before."""
    if not rule.open_end or rule.within is None:
        return []
    n, unit = rule.within
    waits = {i.event for i in instances(rule, rows) if i.verdict == UNK and i.missing}
    begun = [
        timestamp(r[TIME]) for r in rows if r[ACT] in rule.trigger and identifier(r.get("EventID")) in waits
    ]
    days = [
        pd.Timestamp(t, tz="UTC").tz_convert(readings.ZONE) + pd.DateOffset(**{f"{unit}s": n}) for t in begun
    ]
    return sorted({f"{d:%Y-%m-%d}" for d in days})


def instances(rule: Rule, rows: Sequence[Mapping]) -> list[Instance]:
    found = [_instance(rule, rows, x) for x in first(rule, rows)]
    if not rule.every and len({i.verdict for i in found}) > 1:
        # Which of them came first decides, and the log does not say which did.
        return [i._replace(verdict=UNK, missing=()) for i in found]
    return found


def supported(rule: Rule, rows: Sequence[Mapping]) -> list[tuple[Instance, tuple]]:
    """Each trigger with the records its verdict rests on: itself, the creation of its offer, and every
    record that alone fulfils a step for it. A record of another offer never appears."""
    out = []
    for x, i in zip(first(rule, rows), instances(rule, rows), strict=True):
        base = [r for r in rows if r[ACT] == CREATE and i.offer and identifier(r.get("EventID")) == i.offer]
        t = timestamp(x.get(TIME))
        mine = [
            y
            for y in rows
            if t is not None and any(y[ACT] in g and _group(rule, [*base, y], g, x, t) for g in rule.needed)
        ]
        used = [x, *(r for r in base if r is not x), *(y for y in mine if y not in base)]
        out.append((i, tuple(identifier(r.get("EventID")) for r in used)))
    return out


def first(rule: Rule, rows: Sequence[Mapping]) -> list[Mapping]:
    """The triggers to check: each of them, or else every one that may have been the first."""
    triggers = [r for r in rows if r[ACT] in rule.trigger]
    if rule.every:
        return triggers
    times = [timestamp(r.get(TIME)) for r in triggers]
    start = min((t for t in times if t is not None), default=None)
    return [r for r, t in zip(triggers, times, strict=True) if t in (None, start)]


def verdict(rule: Rule, rows: Sequence[Mapping]) -> str:
    found = {i.verdict for i in instances(rule, rows)}
    return next((v for v in (NO, UNK, YES) if v in found), OFF)


def catalogue() -> dict[str, Rule]:
    """The controls of v9.0 that need nothing beyond the three operators."""
    scoped = {"R05", "R07", "R09", "R16"}
    out = {}
    for code in ("R01", "R05", "R07", "R08", "R09", "R15", "R16"):
        r = catalog()[code]
        before = r.template == "Precedence"
        trigger, needed = (r.b, r.a) if before else (r.a, r.b)
        within = (r.days, "day") if r.days else None
        out[code] = Rule(code, BEFORE if before else AFTER, (trigger,), ((needed,),), within, code in scoped)
    return out


# --- from a drafted norm ------------------------------------------------------------------


def refusal(norm: Mapping) -> str | None:
    """Why no rule is made from this norm, from the one table of what is supported."""
    return capability.refusal(norm)


OPERATORS = {
    capability.NEEDS_BEFORE: BEFORE,
    capability.NOT_UNTIL: BEFORE,  # the act that is not allowed yet calls for the event it waits for
    capability.DUE_AFTER: AFTER,
    capability.NOT_WITHIN: NOT_WITHIN,
}


def unlinked(name: str, norm: Mapping, links: Mapping[str, Mapping]) -> str | None:
    """Why a norm the table supports still gives no rule: some event has nothing that could call for it."""
    events = list(readings.event_ids(name, norm))
    if any(e not in links for e in events):
        return "Chưa nối sự kiện của quy phạm này với hoạt động nào."
    calls = capability.calling(norm, events)
    if not links[calls]["options"]:
        return "Nhật ký không ghi sự kiện làm phát sinh việc kiểm."
    if capability.operator(norm) == capability.NOT_WITHIN and not all(links[e]["options"] for e in events):
        return "Nhật ký không ghi một trong hai sự kiện của điều cấm."
    return None


def compile_norm(name: str, norm: Mapping, links: Mapping[str, Mapping]) -> list[Rule]:
    """One rule for each way to link the events. Empty when an event has no trace in the log."""
    if refusal(norm) or unlinked(name, norm, links):
        return []
    out: dict[tuple, Rule] = {}
    window, op = norm["kind"] == readings.WINDOW, OPERATORS[capability.operator(norm)]
    events = list(readings.event_ids(name, norm))
    calls = events.index(capability.calling(norm, events))
    # An event without a trace stays in the rule as a gap: it can only be seen in a document.
    untraced = {"activities": [], "gap": "nhật ký không ghi bước này"}
    for combo in product(*(links[e]["options"] or [untraced] for e in events)):
        groups = [tuple(sorted(o["activities"])) for o in combo]
        trigger, others = groups[calls], [g for i, g in enumerate(groups) if i != calls]
        if set(trigger) & {a for g in others for a in g}:
            continue  # one activity cannot be both events
        needed = tuple(g for g in others if g)
        gaps = tuple(dict.fromkeys(o["gap"] for o in combo if o["gap"]))
        field = next((o["field"] for o in combo if o.get("field")), "")
        shape = (trigger, needed, field)
        if shape in out:
            out[shape] = out[shape]._replace(gaps=tuple(dict.fromkeys((*out[shape].gaps, *gaps))))
            continue
        out[shape] = Rule(
            f"{name}.Q{len(out) + 1}",
            op,
            trigger,
            needed,
            verify.durations(norm["limit"])[0] if window else None,
            any(map(is_offer, trigger)) and any(is_offer(a) for g in needed for a in g),
            calendar=window,
            open_end=op == AFTER,
            ban=norm["modality"] == capability.BAN,
            gaps=gaps,
            condition=norm["condition"],
            field=field,
        )
    return list(out.values())


# --- examples, written without the engine ---------------------------------------------------

Step = tuple  # activity, day, offer, then the state when it is not "complete", then the value of `field`


def trace(steps: Sequence[Step], field: str = "") -> list[dict]:
    return [
        {**row, "EventID": row["OfferID"] if row[ACT] == CREATE else f"e{i}"}
        | ({field: s[4] if len(s) > 4 else None} if field and row[ACT] == CREATE else {})
        for i, (row, s) in enumerate(zip(readings._trace(steps), steps, strict=True))
    ]


OTHER = "A_later record"  # no activity of the bank: it only shows that the log goes on


def _made(offer_name: str, value: float | None) -> Step:
    return CREATE, -1, offer_name, "complete", value


def _end(rule: Rule) -> int:
    """Days from 1 March 2016, the first day of every example, to the last day of the period."""
    if rule.within is None:
        return 1
    n, unit = rule.within
    start = pd.Timestamp("2016-03-01")
    return (start + pd.DateOffset(**{f"{unit}s": n}) - start).days


def examples(rule: Rule) -> list[tuple[str, list[Step]]]:
    """(expected verdict, small log) on both sides of each choice the rule makes."""
    if rule.field:
        x = (rule.trigger[0], 1, "a")
        zero = UNK if rule.blank else NO
        return [
            (OFF, [_made("a", 500)]),
            (YES, [_made("a", 500), x]),
            (zero, [_made("a", 0), x]),
            (zero, [_made("a", 0), _made("b", 500), x]),
            (UNK, [_made("a", None), x]),
        ]
    if not rule.needed:
        made = _made("a", None)
        return [(OFF, [made]), *((YES, [made, (t, 1, "a")]) for t in rule.trigger)]
    base, last = [(CREATE, -1, "a"), (CREATE, -1, "b")], _end(rule)
    first = [(g[0], 0, "a") for g in rule.needed]
    x = rule.trigger[0]
    if rule.op == BEFORE:
        out = [(OFF, first), (NO, [(x, 1, "a")]), (NO, [(x, 0, "a"), *((a, 1, o) for a, _, o in first)])]
        out += [(YES, [*first, (t, 1, "a")]) for t in rule.trigger]
        for i, group in enumerate(rule.needed):
            rest = first[:i] + first[i + 1 :]
            out += [(YES, [*rest, (a, 0, "a"), (x, 1, "a")]) for a in group]
        if rule.same_offer and is_offer(x) and all(is_offer(a) for a, *_ in first):
            out.append((NO, [*((a, 0, "b") for a, *_ in first), (x, 1, "a")]))
    elif rule.op == AFTER:
        y = rule.needed[0][0]
        past = [(OTHER, last + 1, "")] if rule.open_end else []  # the log goes on until the period is over
        out = [
            (OFF, [(y, 0, "a")]),
            (NO, [(x, 0, "a"), *past]),
            (NO, [(y, 0, "a"), (x, 1, "a"), *([(OTHER, last + 2, "")] if past else [])]),
        ]
        if rule.open_end:
            out.append((UNK, [(x, 0, "a"), (OTHER, last, "")]))
        out += [(YES, [(x, 0, "a"), (a, last, "a")]) for a in rule.needed[0]]
        if rule.within:
            out.append((NO, [(x, 0, "a"), (y, last + 1, "a")]))
    else:
        y = rule.needed[0][0]
        out = [
            (YES, [(x, 1, "a")]),
            (NO, [(y, 0, "a"), (x, last, "a")]),
            (YES, [(y, 0, "a"), (x, last + 1, "a")]),
        ]
    return [(want, [*base, *steps]) for want, steps in out]


def failures(rule: Rule) -> list[str]:
    """Examples the engine judges differently. Must be empty before a person sees the rule."""
    found = [(want, verdict(rule, trace(steps, rule.field)), steps) for want, steps in examples(rule)]
    return [f"{steps}: {got}, cần {want}" for want, got, steps in found if want != got]
