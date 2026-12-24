"""One check of the records of a case, for every way in: a command, a direct call, a reviewer, a batch.

What makes it impossible to say whose case this is sets the whole case aside. A fault in one record
does not: `faults` names it, the checks that lean on that record stay open and the others go on.
Nothing is repaired or made up here.
"""

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from numbers import Number
from typing import NamedTuple

import numpy as np
import pandas as pd

from v90.core.graph import ACT, CASE, CREATE, LIFE, TIME, identifier
from v90.core.sql import timestamp

NUMBERS = ("OfferedAmount", "CreditScore", "NumberOfTerms", "MonthlyCost", "case:RequestedAmount")
NO_NAME, NO_OFFER, DANGLING, TWICE = ("no EventID", "no OfferID", "offer never created", "EventID used twice")
NO_TIME, NO_STATE, NOT_NUMBER = "no usable time", "no lifecycle", "not a number"


class Quarantined(ValueError):
    """The records cannot be told to belong to one case of one source."""


class Fault(NamedTuple):
    row: int
    activity: str
    what: str
    field: str = ""


def empty(value: object) -> bool:
    return value is None or (pd.api.types.is_scalar(value) and pd.isna(value)) or value == ""


def number(value: object) -> float | None:
    """A finite number, or None. True is not 1 and "inf" is no amount."""
    if isinstance(value, bool | np.bool_) or not isinstance(value, Number | str):
        return None
    try:
        found = float(value)
    except (TypeError, ValueError):
        return None
    return found if math.isfinite(found) else None


def refusal(rows: Sequence[Mapping]) -> str | None:
    """Why these rows are not one case of one source, in words that hold no value from them."""
    if len({identifier(r.get(CASE)) for r in rows} | {None}) > 2 or any(
        identifier(r.get(CASE)) is None for r in rows
    ):
        return "Các bản ghi không cùng một mã hồ sơ, hoặc có bản ghi thiếu mã."
    for field, name in (("source", "nguồn"), ("version", "phiên bản")):
        if any(field in r for r in rows):
            found = {identifier(r.get(field)) for r in rows}
            if None in found or len(found) > 1:
                return f"Các bản ghi không cùng {name}, hoặc có bản ghi thiếu {name}."
    if any(identifier(r.get(ACT)) is None for r in rows):
        return "Có bản ghi không cho biết hoạt động."
    return None


def require(rows: Sequence[Mapping]) -> None:
    if why := refusal(rows):
        raise Quarantined(why)


def _faults(i: int, r: Mapping, created: set, seen: Counter) -> list[Fault]:
    act, event = r[ACT], identifier(r.get("EventID"))
    offer = identifier(r.get("OfferID"))
    linked = act.startswith("O_") and act != CREATE
    found = [
        (event is None, NO_NAME, "EventID"),
        (seen[event] > 1 and event is not None, TWICE, "EventID"),
        (linked and offer is None, NO_OFFER, "OfferID"),
        (linked and offer is not None and offer not in created, DANGLING, "OfferID"),
        (timestamp(r.get(TIME)) is None, NO_TIME, TIME),
        (identifier(r.get(LIFE)) is None, NO_STATE, LIFE),
    ]
    found += [(not empty(r.get(f)) and number(r.get(f)) is None, NOT_NUMBER, f) for f in NUMBERS]
    return [Fault(i, act, what, field) for bad, what, field in found if bad]


def faults(rows: Sequence[Mapping]) -> list[Fault]:
    """What is wrong with single records of a case that `refusal` lets through."""
    seen = Counter(identifier(r.get("EventID")) for r in rows)
    created = {identifier(r.get("EventID")) for r in rows if r[ACT] == CREATE}
    return [f for i, r in enumerate(rows) for f in _faults(i, r, created, seen)]


def _offers(rows: Sequence[Mapping]) -> set[str]:
    made = {identifier(r.get("EventID")) for r in rows if identifier(r.get(ACT)) == CREATE}
    return (made | {identifier(r.get("OfferID")) for r in rows}) - {None}


def shared(cases: Mapping[str, Sequence[Mapping]]) -> set[str]:
    """Offer numbers that more than one case uses. Nobody can say whose they are."""
    seen = Counter(o for rows in cases.values() for o in _offers(rows))
    return {o for o, n in seen.items() if n > 1}


def alone(case: str, cases: Mapping[str, Sequence[Mapping]]) -> list[Mapping]:
    """The records of a case without the offer numbers another case uses too. The records stay, and the
    checks that need to know the offer ask for it; the others go on. So whoever works on this case can
    learn that some other case uses one of its offer numbers, and nothing else about that case."""
    rows, mine = cases.get(case, []), _offers(cases.get(case, []))
    odd = mine & {o for c, rs in cases.items() if c != case for o in _offers(rs)} if mine else set()
    if not odd:
        return list(rows)
    names = ("EventID", "OfferID")
    return [r | {k: None for k in names if k in r and identifier(r[k]) in odd} for r in rows]
