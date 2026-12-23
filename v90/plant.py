"""True violations planted into sound logs: the process broke the rule and the log is right.

Thirteen of the 21 scored rules are never broken in the dev logs, so natural data cannot
show whether the system would notice. Each mechanism below changes what happened, and the
closed-world verdict on the changed whole log must be a violation.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from random import Random

import pandas as pd

from .core import sql as controls
from .core.graph import ACT, CREATE, LIFE, TIME, catalog, identifier
from .logic.assumptions import EXISTENCE_FIELD, GUARDS, NO, roles
from .repair import CASE

HOUR = pd.Timedelta(hours=1)
FIELD = {**GUARDS, **EXISTENCE_FIELD}
BETWEEN = ("W_Validate application", "W_Complete application", "W_Call after offers")
MISSING = ("absent", "one absent")  # these look exactly like a lost record
MECHANISMS = (*MISSING, "value", "forbidden", "between", "order", "late")


def pool(logs: Iterable[Sequence[Mapping]]) -> Mapping[str, list]:
    """Real events to copy attributes from."""
    out = defaultdict(list)
    for rows in logs:
        for r in rows:
            out[r[ACT]].append(r)
    return dict(out)


def _time(row):
    return pd.to_datetime(row[TIME])


def _at(row, t):
    return {**row, TIME: t.isoformat()}


def _new(rows, act, t, events, rng):
    row = dict(rng.choice(events[act]))
    row |= {k: rows[0][k] for k in CASE if k in rows[0]}
    row |= {"EventID": f"planted{rng.randrange(10**9)}", LIFE: "complete", TIME: t.isoformat()}
    offers = [identifier(r["EventID"]) for r in rows if r[ACT] == CREATE]
    return row | ({"OfferID": offers[-1]} if act.startswith("O_") and offers else {})


def _values(rows, code):
    field = FIELD[code]
    zero = False if field == "Selected" else 0.0
    everywhere = field.startswith("case:")
    yield "value", [{**r, field: zero} if everywhere or r[ACT] == CREATE else r for r in rows]


def _forbidden(rows, code, events, rng):
    rule = catalog()[code]
    first = [r for r in rows if r[ACT] == rule.a]
    second = [r for r in rows if r[ACT] == rule.b]
    if first and rule.b in events:
        yield "forbidden", [*rows, _new(rows, rule.b, _time(first[-1]) + HOUR, events, rng)]
    elif second and rule.a in events and rule.template == "Not Co-Existence":
        yield "forbidden", [*rows, _new(rows, rule.a, _time(second[-1]) + HOUR, events, rng)]


def _order(rows, code, events, rng):
    """The needed event is on record, but in the wrong place or too late."""
    rule = catalog()[code]
    trigger, need = roles(rule)
    x = [_time(r) for r in rows if r[ACT] == trigger]
    y = [_time(r) for r in rows if r[ACT] == need]
    if not x or not y:
        return
    if rule.template.startswith("Chain"):
        act = rng.choice([a for a in BETWEEN if a in events])
        yield "between", [*rows, _new(rows, act, min(x[0], y[0]) + abs(y[0] - x[0]) / 2, events, rng)]
        return
    if need == rule.a:
        yield "order", [_at(r, max(x) + HOUR) if r[ACT] == need else r for r in rows]
        return
    yield "order", [_at(r, min(x) - HOUR) if r[ACT] == need else r for r in rows]
    if rule.days:
        wait = pd.Timedelta(days=rule.days + 10)
        yield "late", [_at(r, _time(r) + wait) if r[ACT] == need else r for r in rows]


def _absent(rows, code, rng):
    need = roles(catalog()[code])[1]
    have = [i for i, r in enumerate(rows) if r[ACT] == need]
    yield "absent", [r for r in rows if r[ACT] != need]
    if len(have) > 1:
        i = rng.choice(have)
        yield "one absent", [*rows[:i], *rows[i + 1 :]]


def broken(
    rows: Sequence[Mapping], code: str, events: Mapping[str, list], rng: Random
) -> Iterator[tuple[str, list]]:
    """(mechanism, whole log) for every way this rule can be broken in this case."""
    rule = catalog()[code]
    if any(pd.isna(pd.to_datetime(r.get(TIME), errors="coerce")) for r in rows):
        return
    if code in FIELD:
        made = _values(rows, code)
    elif rule.template.startswith("Not"):
        made = _forbidden(rows, code, events, rng)
    else:
        made = (*_absent(rows, code, rng), *_order(rows, code, events, rng))
    for name, new in made:
        new = controls.visible(new)
        if new and controls.sql(new, True)[code] == NO:
            yield name, new
