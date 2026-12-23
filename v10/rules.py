"""Rules as data, and one small engine that runs them.

The model never writes code. A drafted norm becomes a `Rule`: one of three operators on activity
sets, with every choice the law leaves open as a field of its own, so another reading of the law is
another value of a field (assume.py). The engine is written apart from the SQL of v9.0 and has to
agree with it on every control both can express.

BEFORE      each trigger needs the other events before it
AFTER       each trigger needs the other events after it, within the period if there is one
NOT_WITHIN  a trigger may not follow the other event within the period
"""

from collections.abc import Mapping, Sequence
from itertools import product
from typing import NamedTuple

import pandas as pd

from lawkg import readings, verify
from v90.core.graph import ACT, CREATE, DAY, LIFE, TIME, catalog, identifier
from v90.core.sql import NO, OFF, UNK, YES, timestamp

BEFORE, AFTER, NOT_WITHIN = "before", "after", "not within"
COMPLETE, BEGUN = "complete", "begun"
UNITS = ("day", "month", "year")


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


def _known_offer(rows: Sequence[Mapping], name: str | None, t: int) -> bool:
    """An offer counts as identified when exactly one completed creation of it came first."""
    made = [
        r for r in rows
        if name and r[ACT] == CREATE and identifier(r.get("EventID")) == name
        and str(r.get(LIFE)).lower() == "complete" and (u := timestamp(r.get(TIME))) is not None and u <= t
    ]  # fmt: skip
    return len(made) == 1


def _group(rule: Rule, rows: Sequence[Mapping], group: tuple, x: Mapping, t: int) -> bool | None:
    """Did an activity of the group happen where it should? None when the log cannot say."""
    scoped, unclear = rule.same_offer and is_offer(x[ACT]), False
    for y in rows:
        if y[ACT] not in group or y is x or (scoped and is_offer(y[ACT]) and offer(y) != offer(x)):
            continue
        u = timestamp(y.get(TIME))
        if u is not None and _relation(rule, t, u):
            if _done(rule, y):
                return True
            unclear = True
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
    return Instance(event, name, NO if absent else UNK if any(s is None for s, _ in found) else YES, absent)


def instances(rule: Rule, rows: Sequence[Mapping]) -> list[Instance]:
    triggers = [r for r in rows if r[ACT] in rule.trigger]
    if not rule.every:
        timed = [r for r in triggers if timestamp(r.get(TIME)) is not None]
        triggers = (
            [min(timed, key=lambda r: timestamp(r[TIME]))]
            if len(timed) == len(triggers) and timed
            else triggers
        )
    return [_instance(rule, rows, x) for x in triggers]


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
    """Why no rule is made from this norm. A right is never a duty, so using it late breaks nothing."""
    if norm["problems"]:
        return "Bộ kiểm đã từ chối bản nháp này."
    if norm["kind"] == readings.CONTENT:
        return "Nghĩa vụ về nội dung, phải đối chiếu chứng từ."
    if norm["modality"] not in ("obligation", "prohibition"):
        return "Không phải nghĩa vụ hay điều cấm."
    limit = verify.OPEN.sub("", norm["limit"]).strip(" ,")
    if norm["kind"] == readings.ORDER:
        # "At least 14 days before" and "within 14 days before" look alike and mean the opposite.
        return "Chưa hỗ trợ thứ tự kèm thời hạn." if limit else None
    if len(norm["earlier"]) != 1:
        return "Chưa hỗ trợ thời hạn tính từ nhiều mốc."
    if [u in UNITS for _, u in verify.durations(limit)] != [True]:
        return "Chỉ hỗ trợ một thời hạn tính bằng ngày, tháng hoặc năm."
    return None


def compile_norm(name: str, norm: Mapping, links: Mapping[str, Mapping]) -> list[Rule]:
    """One rule for each way to link the events. Empty when an event has no trace in the log."""
    if refusal(norm):
        return []
    out: dict[tuple, Rule] = {}
    window = norm["kind"] == readings.WINDOW
    for combo in product(*(links[e]["options"] for e in readings.event_ids(name, norm))):
        groups = [tuple(sorted(o["activities"])) for o in combo]
        first, last = tuple(groups[:-1]), groups[-1]
        if set(last) & {a for g in first for a in g}:
            continue  # one activity cannot be both events
        op = BEFORE if not window else NOT_WITHIN if norm["modality"] == "prohibition" else AFTER
        trigger, needed = (first[0], (last,)) if op == AFTER else (last, first)
        gaps = tuple(dict.fromkeys(o["gap"] for o in combo if o["gap"]))
        shape = (trigger, needed)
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
            gaps=gaps,
            condition=norm["condition"],
        )
    return list(out.values())


# --- examples, written without the engine ---------------------------------------------------

Step = tuple  # activity, day, offer, and the state when it is not "complete"


def trace(steps: Sequence[Step]) -> list[dict]:
    return [
        {**row, "EventID": row["OfferID"] if row[ACT] == CREATE else f"e{i}"}
        for i, row in enumerate(readings._trace(steps))
    ]


def _end(rule: Rule) -> int:
    """Days from 1 March 2016, the first day of every example, to the last day of the period."""
    if rule.within is None:
        return 1
    n, unit = rule.within
    start = pd.Timestamp("2016-03-01")
    return (start + pd.DateOffset(**{f"{unit}s": n}) - start).days


def examples(rule: Rule) -> list[tuple[str, list[Step]]]:
    """(expected verdict, small log) on both sides of each choice the rule makes."""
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
        out = [(OFF, [(y, 0, "a")]), (NO, [(x, 0, "a")]), (NO, [(y, 0, "a"), (x, 1, "a")])]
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
    found = [(want, verdict(rule, trace(steps)), steps) for want, steps in examples(rule)]
    return [f"{steps}: {got}, cần {want}" for want, got, steps in found if want != got]
