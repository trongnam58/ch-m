"""Random damage used only to train the release model.

Each copy receives one to eight basic operations at random places. The benchmark
families F1 to F18 never train the model. They reuse the same kinds of operation (a
lost event, a wrong time, a wrong link) but aim at the events a rule depends on, and
nothing here knows the rules. So the benchmark is an unseen error mix, not an unseen
kind of edit.
"""

from random import Random

import pandas as pd

from ..core import sql as controls
from ..core.graph import ACT, CREATE, LIFE, TIME

COPIES = 40
EDITS = (1, 1, 1, 2, 3, 5, 8)
HOURS = (1, 6, 24, 24 * 7, 24 * 30)
UNFINISHED = ("schedule", "start", "suspend", "ate_abort", "withdraw")
FIELDS = (
    "CreditScore",
    "MonthlyCost",
    "OfferedAmount",
    "NumberOfTerms",
    "Selected",
    "case:RequestedAmount",
)


def _swap(rows, i, **changes):
    return [*rows[:i], {**rows[i], **changes}, *rows[i + 1 :]]


def _moved(row, hours):
    t = pd.to_datetime(row.get(TIME), errors="coerce")
    return None if pd.isna(t) else (t + pd.Timedelta(hours=hours)).isoformat()


def _offers(rows):
    return sorted({str(r["EventID"]) for r in rows if r[ACT] == CREATE})


def _linked(rows):
    return [i for i, r in enumerate(rows) if r[ACT].startswith("O_") and r[ACT] != CREATE]


def lose_event(rows, rng):
    i = rng.randrange(len(rows))
    return [*rows[:i], *rows[i + 1 :]]


def lose_activity(rows, rng):
    act = rng.choice(sorted({r[ACT] for r in rows}))
    return [r for r in rows if r[ACT] != act]


def lose_offer(rows, rng):
    offers = _offers(rows)
    if not offers:
        return rows
    gone = rng.choice(offers)
    return [r for r in rows if gone not in (r["EventID"], r.get("OfferID"))]


def lose_time(rows, rng):
    return _swap(rows, rng.randrange(len(rows)), **{TIME: None})


def shift_time(rows, rng):
    i = rng.randrange(len(rows))
    t = _moved(rows[i], rng.choice((-1, 1)) * rng.choice(HOURS))
    return rows if t is None else _swap(rows, i, **{TIME: t})


def lose_link(rows, rng):
    linked = _linked(rows)
    return _swap(rows, rng.choice(linked), OfferID=None) if linked else rows


def wrong_link(rows, rng):
    linked, offers = _linked(rows), _offers(rows)
    if not linked or len(offers) < 2:
        return rows
    i = rng.choice(linked)
    return _swap(rows, i, OfferID=rng.choice([o for o in offers if o != rows[i].get("OfferID")]))


def wrong_lifecycle(rows, rng):
    return _swap(rows, rng.randrange(len(rows)), **{LIFE: rng.choice(UNFINISHED)})


def conflicting_copy(rows, rng):
    i = rng.randrange(len(rows))
    t = _moved(rows[i], rng.choice((0.02, 1, 24)))
    if t is None:
        return rows
    twin = {**rows[i], TIME: t, LIFE: rng.choice(("complete", "schedule"))}
    return [*rows[:i], twin, *rows[i:]]


def wrong_value(rows, rng):
    made = [i for i, r in enumerate(rows) if r[ACT] == CREATE]
    if not made:
        return rows
    i, name = rng.choice(made), rng.choice(FIELDS)
    old = rows[i].get(name)
    new = not old if name == "Selected" else rng.choice((None, 0.0 if old else 700.0))
    if name.startswith("case:") and rng.random() < 0.5:
        return [{**r, name: new} for r in rows]
    return _swap(rows, i, **{name: new})


EDIT = (
    lose_event,
    lose_event,
    lose_activity,
    lose_offer,
    lose_time,
    shift_time,
    lose_link,
    wrong_link,
    wrong_lifecycle,
    conflicting_copy,
    wrong_value,
)


def corrupt(rows: list[dict], rng: Random) -> list[dict]:
    """A damaged copy in view order. The input rows are not changed."""
    for _ in range(rng.choice(EDITS)):
        if len(rows) < 3:
            break
        rows = rng.choice(EDIT)(rows, rng)
    return controls.visible(rows)
