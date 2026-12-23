"""Compare the SQL labels of v9.0 with a second checker. Offline, dev cases only.

python -m research.second_check.compare                 # the 125 logs as they are
python -m research.second_check.compare --copies 24     # and about 3,000 altered logs, about a minute

second.py was written by an AI assistant from the rule texts before it opened the SQL, and is kept
as it was at its first run. Its agreement says the SQL does what the texts and the stated
conventions say. It does not say that a rule is right, and it is no expert's opinion.
"""

import argparse
import random
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from v90.base import facts
from v90.core import sql

from . import second
from .second import CREATE, NA, NO, YES, A, L, T

SEED, WORKERS = 20261223, 3
ACTS = {x for _, a, b in [*second.PAIR.values(), *second.OFFER.values()] for x in (a, b)} | {
    "A_Denied",
    "A_Cancelled",
    "O_Cancelled",
    "O_Refused",
    "A_Accepted",
}
FIELDS = ["CreditScore", "OfferedAmount", "MonthlyCost", "NumberOfTerms", "Selected", "case:RequestedAmount"]
EDITS = ["drop", "drop", "move", "move", "value", "add", "add", "finish call"]
SHIFTS = [0.01, 1, 5, 14, 20, 30, 45]
Rows = list[dict]


def _later(rng: random.Random) -> pd.Timedelta:
    return pd.Timedelta(milliseconds=rng.randrange(1, 60000), microseconds=rng.randrange(1000))


def _moved(rows: Rows, i: int, rng: random.Random) -> Rows:
    days = rng.choice([-1, 1]) * rng.choice(SHIFTS) * rng.uniform(0.9, 1.1)
    time = pd.Timestamp(rows[i][T]) + pd.Timedelta(days=days) + _later(rng)
    return [*rows[:i], rows[i] | {T: time.isoformat()}, *rows[i + 1 :]]


def _emptied(rows: Rows, rng: random.Random) -> Rows:
    field = rng.choice(FIELDS)
    if field.startswith("case:"):
        return [r | {field: 0.0} for r in rows]
    made = [i for i, r in enumerate(rows) if r[A] == CREATE]
    if not made:
        return rows
    i = rng.choice(made)
    return [*rows[:i], rows[i] | {field: False if field == "Selected" else 0.0}, *rows[i + 1 :]]


def _added(rows: Rows, pool: Mapping[str, Rows], rng: random.Random) -> Rows:
    new = dict(rng.choice(pool[rng.choice(sorted(ACTS - {CREATE, "A_Create Application"}))]))
    new |= {k: v for k, v in rows[0].items() if k.startswith("case:")}
    offers = [r["EventID"] for r in rows if r[A] == CREATE]
    if new[A].startswith("O_"):
        if not offers:
            return rows
        new["OfferID"] = rng.choice(offers)
    at = pd.Timestamp(rng.choice(rows)[T]) + pd.Timedelta(days=rng.choice([0, 0, 1, 10, 35]))
    return [*rows, new | {"EventID": f"new{rng.randrange(10**9)}", T: (at + _later(rng)).isoformat()}]


def altered(rows: Rows, pool: Mapping[str, Rows], rng: random.Random) -> Rows:
    """One random change of an event that some rule reads."""
    places = [i for i, r in enumerate(rows) if r[A] in ACTS]
    kind, i = rng.choice(EDITS), rng.choice(places)
    if kind == "drop":
        return [*rows[:i], *rows[i + 1 :]]
    if kind == "move":
        return _moved(rows, i, rng)
    if kind == "value":
        return _emptied(rows, rng)
    if kind == "add":
        return _added(rows, pool, rng)
    call = ("W_Call after offers", "ate_abort")
    return [r | {L: "complete"} if (r[A], r[L]) == call else r for r in rows]


def copies(logs: Mapping[str, Rows], many: int) -> Iterator[Rows]:
    """`many` altered copies of each log with one or two changes. Copies with equal times are left out."""
    rng, pool = random.Random(SEED), defaultdict(list)
    for rows in logs.values():
        for r in rows:
            pool[r[A]].append(r)
    for case in sorted(logs):
        for _ in range(many):
            rows = altered(logs[case], pool, rng)
            if rng.random() < 0.5 and any(r[A] in ACTS for r in rows):
                rows = altered(rows, pool, rng)
            if not frame(rows)[T].duplicated().any():
                yield rows


def frame(rows: Rows) -> pd.DataFrame:
    out = pd.DataFrame(rows)
    out[T] = pd.to_datetime(out[T], utc=True, format="ISO8601")
    return out


def pairs(logs: Sequence[Rows], stated: bool = True) -> dict[str, Counter]:
    """rule -> (SQL verdict, second verdict) -> logs. `stated`: with the conventions written in the project."""
    out = defaultdict(Counter)
    for rows in logs:
        ours, theirs = sql.sql(sql.visible(rows), True), second.judge(frame(rows), stated)
        for rule, verdict in theirs.items():
            out[rule][ours[rule], verdict] += 1
    return dict(out)


def summary(found: Mapping[str, Counter]) -> dict:
    """Agreement on "violated or not", where the SQL gives a verdict at all."""
    judged = Counter()
    for counts in found.values():
        judged.update({k: n for k, n in counts.items() if k[0] in (YES, NO, NA)})
    return {
        "pairs": judged.total(),
        "same": sum(n for (a, b), n in judged.items() if (a == NO) == (b == NO)),
        "violations": sum(n for (a, _), n in judged.items() if a == NO),
        "both": judged[NO, NO],
        "extra": sum(n for (a, b), n in judged.items() if a != NO and b == NO),
        "no SQL verdict": sum(c.total() for c in found.values()) - judged.total(),
    }


def _merged(parts: Sequence[Mapping[str, Counter]]) -> dict[str, Counter]:
    return {rule: sum((p[rule] for p in parts), Counter()) for rule in parts[0]}


def _told(name: str, found: Mapping[str, Counter]) -> None:
    s = summary(found)
    print(
        f"{name}: {s['same']:,}/{s['pairs']:,} the same ({s['same'] / s['pairs']:.2%}); violations found by both "
        f"{s['both']:,}/{s['violations']:,}; extra {s['extra']}; left out, no SQL verdict {s['no SQL verdict']:,}"
    )
    for rule, counts in found.items():
        apart = {
            f"{a} -> {b}": n for (a, b), n in counts.items() if a in (YES, NO, NA) and (a == NO) != (b == NO)
        }
        if apart:
            print(f"  {rule} {apart}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--copies", type=int, default=0, help="altered copies of each case")
    args = parser.parse_args(argv)
    logs = facts.dev().clean
    with ProcessPoolExecutor(WORKERS) as pool:

        def run(all_rows: list, stated: bool = True) -> dict[str, Counter]:
            parts = [all_rows[i::WORKERS] for i in range(WORKERS)]
            return _merged(list(pool.map(pairs, parts, [stated] * WORKERS)))

        rows = [list(r) for r in logs.values()]
        for name, stated in (("rule text only", False), ("with the stated conventions", True)):
            found = run(rows, stated)
            _told(name, {k: v for k, v in found.items() if k != "R06"})
        if args.copies:
            _told("altered logs, with R06", run(list(copies(logs, args.copies))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
