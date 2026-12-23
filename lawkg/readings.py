"""One norm, several readings: which log activities stand for each event of the law.

The model offers options per event. Every combination becomes a reading, so an unclear
event stays unclear instead of being settled by whoever drafts the rule. A right is only
described: using it late, or not at all, is never a violation.
"""

from collections.abc import Mapping, Sequence
from itertools import product
from typing import NamedTuple

import pandas as pd

from v90.core.graph import ACT, CREATE, LIFE, TIME, identifier

from . import verify

ORDER, WINDOW, CONTENT = "order", "window", "content"
# Technical observations only. An absent trace never proves a legal breach.
MET, BROKEN, UNUSED = "đúng thứ tự", "không thấy bước trước", "không thấy mốc sau"
UNKNOWN_OFFER = "chưa xác định offer"
BEGUN = "đã bắt đầu, chưa ghi hoàn tất"
STARTED = frozenset(("start", "suspend", "resume", "ate_abort"))  # states only work of the staff has
INSIDE, OUTSIDE, UNCLEAR = "trong hạn", "ngoài hạn", "thiếu mốc tính hạn"
DEPENDS = "tùy cách hiểu"
IF_APPLIES = ", nếu khoản này áp dụng"
ZONE = "Europe/Amsterdam"  # periods run in calendar days of the bank


def _is_offer(activity: str) -> bool:
    return activity.startswith("O_")


class Reading(NamedTuple):
    id: str
    kind: str
    earlier: tuple[tuple[str, ...], ...]  # every group must have occurred; one activity of it is enough
    later: tuple[str, ...]
    days: int | None
    gaps: tuple[str, ...]  # what the chosen activities do not prove
    condition: str = ""  # when the norm applies, in the words of the law; the log does not say

    @property
    def by_offer(self) -> bool:
        """An offer event answers for its own offer. Work on the whole case counts for each."""
        return any(map(_is_offer, self.later)) and any(_is_offer(a) for g in self.earlier for a in g)

    @property
    def activities(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(a for g in (*self.earlier, self.later) for a in g))


def event_ids(name: str, norm: dict) -> dict[str, str]:
    """event id -> the words of the law, the later event last."""
    texts = [*norm["earlier"], norm["later"]]
    return {f"{name}.E{i}": t for i, t in enumerate(texts, 1)}


def unsupported(norm: dict) -> str | None:
    """Why no log check can be built from this norm, whatever the log records."""
    if norm["kind"] == CONTENT:
        return "Nghĩa vụ về nội dung hoặc hình thức, phải đối chiếu chứng từ."
    if norm["modality"] == verify.DEEMING:
        return "Câu này chỉ nói khi nào coi như đã làm, không buộc ai làm gì."
    if norm["modality"] == "prohibition":
        return "Bản thử chưa hỗ trợ điều cấm."
    if (norm["kind"] == WINDOW) != (norm["modality"] == "right"):
        return "Bản thử chỉ hỗ trợ nghĩa vụ về thứ tự và quyền có thời hạn."
    # "In good time" sets no date: the order is still checkable, and the review lists the open words.
    if norm["kind"] == ORDER and verify.OPEN.sub("", norm["limit"]).strip(" ,"):
        return "Bản thử chưa hỗ trợ nghĩa vụ vừa có thứ tự vừa có thời hạn."
    if norm["kind"] == WINDOW and [u for _, u in verify.durations(norm["limit"])] != ["day"]:
        return "Bản thử chỉ tính thời hạn theo ngày."
    return None


def build(name: str, norm: dict, links: Mapping[str, dict]) -> list[Reading]:
    """Every combination of options. Empty when some event has no trace in the log."""
    if unsupported(norm):
        return []
    days = verify.durations(norm["limit"])[0][0] if norm["kind"] == WINDOW else None
    out: dict[tuple, Reading] = {}
    for combo in product(*(links[e]["options"] for e in event_ids(name, norm))):
        groups = [tuple(sorted(o["activities"])) for o in combo]
        earlier, later = tuple(groups[:-1]), groups[-1]
        if set(later) & {a for g in earlier for a in g}:
            continue  # one activity cannot be both events
        gaps = tuple(dict.fromkeys(o["gap"] for o in combo if o["gap"]))
        shape = (earlier, later)
        if shape in out:
            previous = out[shape]
            out[shape] = previous._replace(gaps=tuple(dict.fromkeys((*previous.gaps, *gaps))))
        else:
            out[shape] = Reading(
                f"{name}.C{len(out) + 1}", norm["kind"], earlier, later, days, gaps, norm["condition"]
            )
    return list(out.values())


def of(drafted: Mapping, key: str) -> list[Reading]:
    """The readings of one norm in a drafted clause. None for a refused or unlinked norm."""
    norm, links = drafted["norms"][key], drafted["links"]
    if norm["problems"] or unsupported(norm) or links is None:
        return []
    return build(key, norm, links)


def _offer(row: Mapping) -> str | None:
    offer = row.get("EventID") if row[ACT] == CREATE else row.get("OfferID")
    return identifier(offer) if isinstance(offer, str) else None


def _day(row: Mapping):
    return pd.Timestamp(row[TIME]).tz_convert(ZONE).date()


def _state(row: Mapping) -> str:
    return str(row.get(LIFE)).lower()


def _judge(reading: Reading, rows: Sequence[Mapping]) -> set[str]:
    out = set()
    for i, row in enumerate(rows):
        if row[ACT] not in reading.later or _state(row) != "complete":
            continue
        earlier = [r for r in rows[:i] if r[TIME] < row[TIME]]
        before = [r for r in earlier if _state(r) == "complete"]
        begun = {r[ACT] for r in earlier if r[ACT].startswith("W_") and _state(r) in STARTED}
        unclear: set[str] = set()  # activities that may be there, on an offer nobody can name
        if reading.by_offer and _is_offer(row[ACT]):
            mine = _offer(row)
            if mine is None:
                unclear = {a for g in reading.earlier for a in g if _is_offer(a)}
            else:
                unclear = {r[ACT] for r in before if _is_offer(r[ACT]) and _offer(r) is None}
            before = [r for r in before if not _is_offer(r[ACT]) or mine and _offer(r) == mine]
        starts = [next((r for r in before if r[ACT] in g), None) for g in reading.earlier]
        absent = [g for g, start in zip(reading.earlier, starts, strict=True) if start is None]
        if absent and all(unclear.intersection(g) for g in absent):
            out.add(UNKNOWN_OFFER)
        elif reading.kind == ORDER:
            excused = all((unclear | begun).intersection(g) for g in absent)
            out.add(MET if not absent else BEGUN if excused else BROKEN)
        elif absent:
            out.add(UNCLEAR)
        else:
            used = (_day(row) - max(_day(s) for s in starts)).days
            out.add(INSIDE if used <= reading.days else OUTSIDE)
    return out


def verdict(reading: Reading, rows: Sequence[Mapping]) -> str:
    """The rows of one case, sorted by time. Only completed activities count as done."""
    found = _judge(reading, rows)
    order = (BROKEN, OUTSIDE, UNKNOWN_OFFER, BEGUN, UNCLEAR, MET, INSIDE)
    return next((v for v in order if v in found), UNUSED)


class Observation(NamedTuple):
    """What the log shows, with what it cannot show kept beside it."""

    result: str
    gaps: tuple[str, ...]
    conditions: tuple[str, ...]

    def label(self) -> str:
        """The result as a person may hear it: never without its condition and its gaps."""
        if self.result == UNUSED:
            return UNUSED
        condition = IF_APPLIES if self.conditions else ""
        warning = ", thiếu bằng chứng" if self.gaps else ""
        return self.result + condition + warning


def observe(reading: Reading, rows: Sequence[Mapping]) -> Observation:
    return Observation(
        verdict(reading, rows), reading.gaps, (reading.condition,) if reading.condition else ()
    )


def combine(items: Sequence[Observation]) -> Observation:
    """Readings disagree about what was observed, never about the wording of a warning."""
    results = [i.result for i in items]
    settled = [x for x in results if x != UNKNOWN_OFFER]
    unsettled = len(settled) < len(results) and len(set(settled)) < 2
    result = UNKNOWN_OFFER if unsettled else together(settled)
    gaps = tuple(dict.fromkeys(g for i in items for g in i.gaps))
    conditions = tuple(dict.fromkeys(c for i in items for c in i.conditions))
    return Observation(result, gaps, conditions)


def stated(reading: Reading, rows: Sequence[Mapping]) -> str:
    return observe(reading, rows).label()


def together(verdicts: Sequence[str]) -> str:
    """One verdict only where every reading gives it."""
    return verdicts[0] if len(set(verdicts)) == 1 else DEPENDS


Step = tuple  # activity, day, offer, and the state when it is not "complete"


def _trace(steps: Sequence[Step]) -> list[dict]:
    start = pd.Timestamp("2016-03-01 09:00", tz="UTC")
    return [
        {
            ACT: a,
            LIFE: s[0] if s else "complete",
            TIME: start + pd.Timedelta(days=d),
            "OfferID": o,
            "EventID": o,
        }
        for a, d, o, *s in steps
    ]


def _elsewhere(reading: Reading) -> list[Step] | None:
    """The earlier events on another offer, which must not count. None if that cannot be shown."""
    chosen = [next(filter(_is_offer, g), g[0]) for g in reading.earlier]
    shared = {a for a in chosen if not _is_offer(a)}
    if not reading.by_offer or not any(
        _is_offer(a) and not shared & set(g) for a, g in zip(chosen, reading.earlier, strict=True)
    ):
        return None
    return [(a, 0, "b" if _is_offer(a) else "a") for a in chosen]


def examples(reading: Reading) -> list[tuple[str, list[Step]]]:
    """(expected verdict, small log): both sides of every choice the compiled rule makes."""
    groups, last, limit = reading.earlier, reading.later[0], reading.days or 1
    good, bad = (MET, BROKEN) if reading.kind == ORDER else (INSIDE, UNCLEAR)
    first = [(g[0], 0, "a") for g in groups]

    def then(steps: Sequence[Step], day: int = limit, activity: str = last) -> list[Step]:
        return [*steps, (activity, day, "a")]

    out = [(UNUSED, first), (bad, [(last, 0, "a"), *((a, 1, o) for a, _, o in first)]), (bad, then(first, 0))]
    out += [(good, then(first, activity=a)) for a in reading.later]
    for i, group in enumerate(groups):
        rest = first[:i] + first[i + 1 :]
        out += [(good, then([*rest, (a, 0, "a")])) for a in group]
        without = [next((a for a in g if a not in group), None) for j, g in enumerate(groups) if j != i]
        if None not in without:
            out.append((bad, then([(a, 0, "a") for a in without])))
            if reading.kind == ORDER and (work := next((a for a in group if a.startswith("W_")), None)):
                others = [(a, 0, "a") for a in without]
                out.append((BEGUN, then([*others, (work, 0, "a", "start")])))
                out.append((bad, then([*others, (work, 0, "a", "schedule")])))
        if reading.kind == WINDOW and len(set().union(*groups)) == sum(map(len, groups)):
            late = [*rest, (group[0], 3, "a")]  # the period runs from the last start
            out += [(INSIDE, then(late, 3 + limit)), (OUTSIDE, then(late, 4 + limit))]
    if (steps := _elsewhere(reading)) is not None:
        out.append((bad, then(steps, activity=next(filter(_is_offer, reading.later)))))
    return out


def failures(reading: Reading) -> list[str]:
    """Examples the compiled reading judges differently from the norm. Must be empty."""
    return [
        f"{steps}: {verdict(reading, _trace(steps))}, expected {want}"
        for want, steps in examples(reading)
        if verdict(reading, _trace(steps)) != want
    ]
