"""Points where the law leaves the check open, as data: what to ask, and what each answer means.

`now` is the answer that v9.0 assumes. `change` is what the other answer does, written as a
change of the log, so the same SQL control judges every reading and no second rule engine
exists. Nobody has answered the questions yet: this file states what is open, not what the
law means.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from itertools import product
from pathlib import Path
from typing import NamedTuple

from v90.base.kg import READ
from v90.core.graph import ACT, CREATE, LIFE, TIME, catalog, identifier
from v90.core.sql import timestamp
from v90.logic.assumptions import activities, number

FILE = Path(__file__).with_name("questions.json")
VOCABULARY = READ | {"O_Sent (online only)", "A_Submitted"}
NEEDED = {
    "treat_as": {"activity", "as"},
    "count_state": {"activity", "state"},
    "only_after": {"activity", "needs", "same_offer"},
    "zero_unrecorded": {"activity", "field"},
}
ANSWERS = ("có", "không")
OPTIONAL = {"zero_unrecorded": {"when", "without"}}


class Question(NamedTuple):
    rules: tuple[str, ...]
    ask: str
    now: str  # the answer v9.0 assumes
    evidence: str  # the document that would settle a case
    reads: frozenset  # activity types the other answer reads and the rule itself may not
    change: Mapping


def _offer(row: Mapping) -> str | None:
    return identifier(row.get("EventID") if row[ACT] == CREATE else row.get("OfferID"))


def _treat_as(rows, c):
    return [{**r, ACT: c["as"]} if r[ACT] == c["activity"] else r for r in rows]


def _count_state(rows, c):
    def counts(r):
        return r[ACT] == c["activity"] and str(r.get(LIFE)).lower() == c["state"]

    return [{**r, LIFE: "complete"} if counts(r) else r for r in rows]


def _only_after(rows, c):
    """Drop the triggers the rule would not apply to. A missing time counts as in order."""

    def at(r):
        return _offer(r) if c["same_offer"] else None, timestamp(r.get(TIME))

    needed = [at(r) for r in rows if r[ACT] == c["needs"]]

    def applies(r):
        of, t = at(r)
        return any(o == of and (u is None or t is None or u <= t) for o, u in needed)

    return [r for r in rows if r[ACT] != c["activity"] or applies(r)]


def _zero_unrecorded(rows, c):
    if any(r[ACT] == c.get("without") for r in rows):
        return rows
    when = c.get("when", {})

    def zero(r):
        fits = r[ACT] == c["activity"] and all(r.get(k) == v for k, v in when.items())
        return fits and number(r.get(c["field"])) == 0

    return [{**r, c["field"]: None} if zero(r) else r for r in rows]


CHANGES: Mapping[str, Callable] = {
    "treat_as": _treat_as,
    "count_state": _count_state,
    "only_after": _only_after,
    "zero_unrecorded": _zero_unrecorded,
}


def raw() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


def _problem(q: Mapping) -> str | None:
    change = q["change"]
    kind = change.get("kind")
    if not q["rules"] or not set(q["rules"]) <= catalog().keys():
        return "needs known rules"
    if not q["ask"].strip() or not q["evidence"].strip():
        return "needs a question and the document that settles it"
    if q["now"] not in ANSWERS:
        return f"`now` must be one of {ANSWERS}"
    if kind not in CHANGES:
        return f"unknown change {kind}"
    given = change.keys() - {"kind"}
    if not NEEDED[kind] <= given <= NEEDED[kind] | OPTIONAL.get(kind, set()):
        return f"wrong fields for {kind}"
    named = {change[k] for k in ("activity", "as", "needs", "without") if k in change}
    if not named | set(q["reads"]) <= VOCABULARY:
        return "unknown activity"
    seen = set(q["reads"]).union(*(activities(k) for k in q["rules"]))
    return None if named <= seen else "`reads` leaves out an activity the change needs"


def parse(data: Mapping) -> dict[str, Question]:
    out = {}
    for name, q in data.items():
        if problem := _problem(q):
            raise ValueError(f"{name}: {problem}")
        out[name] = Question(
            tuple(q["rules"]), q["ask"], q["now"], q["evidence"], frozenset(q["reads"]), q["change"]
        )
    return out


@cache
def load() -> dict[str, Question]:
    return parse(raw())


def of(book: Mapping[str, Question], code: str) -> tuple[str, ...]:
    return tuple(name for name, q in book.items() if code in q.rules)


def readings(book: Mapping[str, Question], code: str) -> list[tuple[str, ...]]:
    """Every set of questions answered the other way, the current reading first."""
    names = of(book, code)
    picks = product((0, 1), repeat=len(names))
    return [tuple(n for n, other in zip(names, pick, strict=True) if other) for pick in picks]


def read_as(book: Mapping[str, Question], rows: Sequence[Mapping], other: Sequence[str]) -> Sequence[Mapping]:
    """The log under this reading. The same object when nothing in it is affected."""
    for name in other:
        change = book[name].change
        new = CHANGES[change["kind"]](rows, change)
        if len(new) != len(rows) or any(a is not b for a, b in zip(new, rows, strict=True)):
            rows = new
    return rows
