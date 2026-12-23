"""Restore lost events from the traces they leave, without ever inventing compliance.

Some events always occur together: an accepted offer and the pending application carry the
same second. `mine` reads such dependencies from clean training logs. `worlds` applies them
to a damaged view and returns up to MANY possible logs; `verdicts` runs the SQL control on
each one. Repairs only add knowledge: they restore a lost event, fill an empty time or
link, or keep one of two conflicting copies.

Three guards keep a real violation from being repaired away:
1. a restored event never fulfils the duty it is needed for;
2. a recorded time is never moved, only noted as a clash;
3. a restored event is not used for a rule whose needed event was its own witness.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from itertools import islice, product
from typing import NamedTuple

import pandas as pd

from .core import sql as controls
from .core.graph import ACT, CREATE, LIFE, TIME, catalog, identifier
from .logic.assumptions import OFF, UNK, roles

SECOND = 10**9
NEAR, TICK, MANY = 5 * SECOND, 10**6, 8
SURE, SOME, SUPPORT = 0.95, 0.05, 10
APP, SENT = "A_Create Application", "O_Sent"
ACCEPTED, CANCELLED, REFUSED, CREATED, RETURNED = (
    "O_Accepted",
    "O_Cancelled",
    "O_Refused",
    "O_Created",
    "O_Returned",
)
ENDS = (ACCEPTED, CANCELLED, REFUSED)
CASE = ("case:concept:name", "case:LoanGoal", "case:ApplicationType", "case:RequestedAmount")
WITNESS = "_witness"  # on a restored row: the event that shows it happened
RULES = {k: r for k, r in catalog().items() if k != "R06"}
# The events that decide between satisfied and violated.
NEED = {k: ({r.a, r.b} if k == "R10" else {roles(r)[1]}) for k, r in RULES.items() if r.b}
PAIRS = {frozenset((r.a, r.b)) for r in RULES.values() if r.b}


class Dependencies(NamedTuple):
    same: frozenset  # (event, its possible partners in the same instant, before or after)
    lives: frozenset  # (activity, lifecycle) seen in sound logs
    order: frozenset  # (a, b): inside one offer a always comes before b


class Gap(NamedTuple):
    """A recorded event whose partner is missing."""

    event: str
    partners: tuple
    time: int
    offer: str | None


def when(row: Mapping) -> int | None:
    return controls.timestamp(row.get(TIME))


def _at(row: Mapping, t: int, **changes) -> dict:
    return {**row, TIME: pd.Timestamp(t, tz="UTC").isoformat(), **changes}


def _life(row: Mapping) -> str:
    return str(row.get(LIFE) or "").lower()


def event_name(row: Mapping) -> str:
    """Work items are told apart by lifecycle; the A_ and O_ events have only one."""
    return row[ACT] if row[ACT][0] in "AO" else f"{row[ACT]}/{_life(row)}"


def offer(row: Mapping) -> str | None:
    return identifier(row.get("EventID" if row[ACT] == CREATE else "OfferID"))


def _step(act: str) -> str:
    """An offer takes each step at most once, whichever way it is sent or ends."""
    return "sent" if act.startswith(SENT) else "end" if act in ENDS else act


def _of_offer(row: Mapping) -> bool:
    return row[ACT][0] == "O"


def _after_creation(row: Mapping) -> bool:
    return _of_offer(row) and row[ACT] != CREATE


# --- learning ---------------------------------------------------------------------------


class _Seen:
    """Counts behind the dependencies."""

    def __init__(self) -> None:
        self.n, self.hit, self.both, self.sign = Counter(), Counter(), Counter(), Counter()
        self.lives, self.pairs, self.before = set(), Counter(), Counter()

    def add(self, rows: Sequence[Mapping]) -> None:
        events = [(when(r), event_name(r), r) for r in rows]
        offers = defaultdict(dict)
        for t, a, r in events:
            self.lives.add((r[ACT], _life(r)))
            self.n[a] += 1
            if _of_offer(r):
                offers[offer(r)][a] = t
            near = {}
            for u, b, q in events:
                apart = _of_offer(r) and _of_offer(q) and offer(r) != offer(q)
                if q is not r and b[0] in "AO" and abs(u - t) <= NEAR and not apart:
                    near.setdefault(b, (u > t) - (u < t))
            for b, s in near.items():
                self.hit[a, b] += 1
                self.sign[a, b] += s
            self.both.update((a, b, c) for b in near for c in near if b < c)
        for e in offers.values():
            self.pairs.update((x, y) for x in e for y in e if x != y)
            self.before.update((x, y) for x in e for y in e if x != y and e[x] < e[y])

    def partners(self, a: str) -> list:
        """One partner that is nearly always there, or two that cover each other."""
        n, hit, sign = self.n[a], self.hit, self.sign
        others = sorted(b for x, b in hit if x == a)
        one = [b for b in others if hit[a, b] >= SURE * n]
        rest = [b for b in others if b not in one and hit[a, b] >= SOME * n]
        out = [(a, (b,), 1 if sign[a, b] >= 0 else -1) for b in one]
        for b in rest:
            for c in rest:
                if b < c and hit[a, b] + hit[a, c] - self.both[a, b, c] >= SURE * n:
                    out.append((a, (b, c), 1 if sign[a, b] + sign[a, c] >= 0 else -1))
        return out


def mine(logs: Iterable[Sequence[Mapping]]) -> Dependencies:
    seen = _Seen()
    for rows in logs:
        seen.add(rows)
    same = [d for a, n in seen.n.items() if n >= SUPPORT for d in seen.partners(a)]
    order = {
        p
        for p, k in seen.pairs.items()
        # The order a rule checks may not be learned: a violation would be repaired away.
        if k >= SUPPORT and seen.before[p] == k and (frozenset(p) not in PAIRS or p[0] == CREATE)
    }
    return Dependencies(frozenset(same), frozenset(seen.lives), frozenset(order))


def gaps(rows: Sequence[Mapping], same: Iterable[tuple]) -> Iterable[Gap]:
    index = defaultdict(list)
    for r in rows:
        if (t := when(r)) is not None:
            index[event_name(r)].append((t, offer(r) if _of_offer(r) else None))
    for a, partners, sign in same:
        for t, o in index.get(a, ()):
            there = any(
                abs(u - t) <= NEAR and (a[0] + b[0] != "OO" or o == q or q is None)
                for b in partners
                for u, q in index.get(b, ())
            )
            if not there:
                yield Gap(a, partners, t + sign * TICK, o if partners[0][0] == a[0] == "O" else None)


# --- repairing --------------------------------------------------------------------------


class _Repair:
    """One view under repair. `notes` collects (kind of repair, activity)."""

    def __init__(self, rows: Sequence[Mapping], known: Dependencies):
        self.known, self.notes = known, set()
        times = [t for t in map(when, rows) if t is not None]
        self.first, self.last = (min(times), max(times)) if times else (None, None)
        self.case, self.made = {}, {}

    def note(self, kind: str, act: str) -> None:
        self.notes.add((kind, act))

    # 1. conflicting copies of one event
    def _supported(self, row, rows):
        t, a = when(row), event_name(row)
        if t is None:
            return False
        names = {b for x, partners, _ in self.known.same if x == a for b in partners}
        names |= {x for x, partners, _ in self.known.same if a in partners}
        return any(
            q.get("EventID") != row.get("EventID")
            and event_name(q) in names
            and (u := when(q)) is not None
            and abs(u - t) <= NEAR
            for q in rows
        )

    def copies(self, rows: Sequence[Mapping]) -> tuple[list, list]:
        """(rows without conflict, one list of candidates per conflict)"""
        groups, base, options = defaultdict(list), [], []
        for r in rows:
            groups[identifier(r.get("EventID")) or id(r)].append(r)
        for group in groups.values():
            if len(group) > 1:
                self.note("copy", group[0][ACT])
                sound = [r for r in group if (r[ACT], _life(r)) in self.known.lives and when(r) is not None]
                sound = sound or group
                if len(sound) > 1:
                    sound = [r for r in sound if self._supported(r, rows)] or sound
                different = {(_life(r), when(r), offer(r)): r for r in sound}
                if len(different) > 1:
                    options.append(list(different.values()))
                    continue
                group = sound[:1]
            base += group
        return base, options

    # 2. lifecycles, and the application whose attributes every row repeats
    def _lifecycles(self, rows):
        lives = self.known.lives
        only = {a for a, s in lives if s == "complete"} - {a for a, s in lives if s != "complete"}
        out = []
        for r in rows:
            if _life(r) != "complete" and r[ACT] in only:
                self.note("life", r[ACT])
                r = {**r, LIFE: "complete"}
            out.append(r)
        return out

    def _application(self, rows):
        filled = {f: Counter(r[f] for r in rows if not _empty(r.get(f))).most_common(1) for f in CASE}
        self.case = {f: v[0][0] for f, v in filled.items() if v}
        start = self.first - TICK
        if not any(r[ACT] == APP for r in rows):
            self.note("restored", APP)
            name = self.case.get(CASE[0], "app")
            row = {**self.case, ACT: APP, LIFE: "complete", "EventID": name, WITNESS: "case"}
            rows = [*rows, _at(row, start)]
        out = []
        for r in rows:
            if r[ACT] == APP:
                r = {**r, **{f: v for f, v in self.case.items() if _empty(r.get(f))}}
                r = _at(r, start) if when(r) is None else r
            out.append(r)
        return out

    # 3. offers that only their later events name
    def _offers(self, rows):
        self.made = {offer(r): r for r in rows if r[ACT] == CREATE}
        for o in sorted({offer(r) for r in rows if _of_offer(r)} - {None}):
            if self._born(o) is not None:
                continue
            later = [(when(r), r[ACT]) for r in rows if _after_creation(r) and offer(r) == o]
            later = [x for x in later if x[0] is not None]
            if not later:
                continue
            t, witness = min(later)
            if o in self.made:
                self.note("time", CREATE)
                new = _at(self.made[o], t - SECOND)
            else:
                self.note("restored", CREATE)
                new = {**self.case, ACT: CREATE, LIFE: "complete", "EventID": o, WITNESS: witness}
                new = _at(new, t - SECOND)
            rows = [r for r in rows if not (r[ACT] == CREATE and offer(r) == o)] + [new]
            self.made[o] = new
        return rows

    def _born(self, o):
        return when(self.made[o]) if o in self.made else None

    # 4. links between events and offers
    def _homes(self, row, taken):
        """Offers this event could belong to."""
        t, act = when(row), row[ACT]
        born = {o: self._born(o) for o in self.made}
        fit = [
            o
            for o in self.made
            if _step(act) not in taken[o] and (t is None or born[o] is None or born[o] <= t)
        ]
        if act == CREATED and t is not None:
            fit = [o for o in fit if born[o] is None or t - born[o] <= NEAR] or fit
        if act == ACCEPTED and len(fit) > 1:
            fit = [o for o in fit if RETURNED in taken[o]] or fit
        return fit

    def _links(self, rows):
        """(rows, one list of (position, row) candidates per unclear link)"""
        rows, taken, options = list(rows), defaultdict(set), []
        for r in rows:
            if _after_creation(r) and offer(r):
                taken[offer(r)].add(_step(r[ACT]))
        for i, r in enumerate(rows):
            if not _after_creation(r):
                continue
            if not offer(r):
                self.note("link", r[ACT])
                homes = self._homes(r, taken)
                if len(homes) == 1:
                    rows[i] = {**r, "OfferID": homes[0]}
                    taken[homes[0]].add(_step(r[ACT]))
                elif homes:
                    options.append([(i, {**r, "OfferID": o}) for o in homes[:3]])
            elif _repeated(rows, r) and (homes := self._homes(r, taken)):
                self.note("relink", r[ACT])
                options.append([(i, r), *((i, {**r, "OfferID": o}) for o in homes[:2])])
        return rows, options

    # 5. empty times: the open place beside a partner, else both ends of the possible span
    def _times(self, rows):
        options = []
        for i, r in enumerate(rows):
            if when(r) is not None or (r[ACT][0] == "W" and r[ACT] != "W_Call after offers"):
                continue
            name, o = event_name(r), offer(r) if _of_offer(r) else None
            spots = sorted(
                {
                    g.time
                    for g in gaps(rows, self.known.same)
                    if name in g.partners and (g.offer is None or o is None or g.offer == o)
                }
            )
            spots = [t for j, t in enumerate(spots) if j == 0 or t - spots[j - 1] > NEAR]
            self.note("place" if len(spots) == 1 else "time", r[ACT])
            options.append([(i, _at(r, t)) for t in (spots or self._span(rows, r, name, o))[:3]])
        return options

    def _span(self, rows, row, name, o):
        others = [
            (event_name(q), t)
            for q in rows
            if q is not row and o and _of_offer(q) and offer(q) == o and (t := when(q)) is not None
        ]
        low = max([t + TICK for a, t in others if (a, name) in self.known.order] + [self.first])
        high = min([t - TICK for a, t in others if (name, a) in self.known.order] + [self.last + TICK])
        return [low, high]

    # 6. lost events whose partner is on record
    def _new(self, act, t, witness, o=None):
        self.note("restored", act)
        row = {**self.case, ACT: act, LIFE: "complete", "EventID": f"restored_{act}_{t}", "OfferID": o}
        return _at(row, t, **{WITNESS: witness})

    def _partners(self, rows):
        """(rows with their lost partners, offers that have ended)"""
        rows, have = list(rows), Counter(r[ACT] for r in rows)
        ended = {offer(r) for r in rows if r[ACT] in ENDS}
        found = [g for g in gaps(rows, self.known.same) if len(g.partners) == 1]
        for a, (b,), t, o in sorted(found, key=str):
            witness = a.split("/")[0]
            if b in (APP, CREATE):
                continue
            if b == CREATED:
                if any(r[ACT] == b and offer(r) == o for r in rows):
                    self.note("clash", b)
                else:
                    rows.append(self._new(b, t, CREATE, o))
                continue
            if have[b] >= (have[a] if a[0] != "W" else sum(event_name(r) == a for r in rows)):
                # As many partners as events: one of the two has a wrong time, nothing is lost.
                self.note("clash", b)
                self.note("clash", witness)
                continue
            if any(r[ACT] == b and (u := when(r)) is not None and abs(u - t) <= NEAR for r in rows):
                continue
            home = self._ending(rows, b, ended)
            rows.append(self._new(b, t, witness, home))
            if home:
                ended.add(home)
        return rows, ended

    def _ending(self, rows, act, ended):
        """The one offer a lost final step must belong to, or None."""
        if act not in ENDS:
            return None
        still = [o for o in self.made if o not in ended]
        if act == ACCEPTED and len(still) > 1:
            back = {offer(r) for r in rows if r[ACT] == RETURNED}
            still = [o for o in still if o in back] or still
        return still[0] if len(still) == 1 else None

    # 7. every offer ends once and every case ends once
    def _endings(self, rows, ended):
        have = {r[ACT]: when(r) for r in rows}
        free = [o for o in self.made if o not in ended]
        final = [r for r in rows if r[ACT] in ENDS]
        why = next((x for x in ("A_Denied", "A_Cancelled", ACCEPTED) if have.get(x)), None)
        if free and why and all(offer(r) is not None for r in final):
            end = REFUSED if "A_Denied" in have else CANCELLED
            late, early = list(rows), list(rows)
            for o in free:
                times = [when(r) for r in rows if _of_offer(r) and offer(r) == o]
                t = max([x for x in times if x is not None] or [have[why]])
                late.append(self._new(end, max(have[why], t) + TICK, why, o))
                early.append(self._new(end, t + TICK, why, o))
            return [late, early]
        closed = {"A_Pending", "A_Denied", "A_Cancelled"} & have.keys()
        times = [t for r in final if (t := when(r)) is not None]
        if self.made and not free and not closed and times and all(r[ACT] == CANCELLED for r in final):
            t, end = max(times), max(t for r in rows if (t := when(r)) is not None)
            spots = [t - TICK] if end - t <= NEAR else [t - TICK, end + TICK]
            return [[*rows, self._new("A_Cancelled", u, CANCELLED)] for u in spots]
        return [rows]

    def logs(self, rows: Sequence[Mapping]) -> Iterable[list]:
        rows, options = self._links(self._offers(self._application(self._lifecycles(rows))))
        # What is on record stays possible: an offer may really have been sent twice. A link
        # may be moved, but no choice may double a step the record does not double.
        chosen = [w for w in _choices(rows, options) if _doubled(w) <= _doubled(rows)]
        for w in chosen or [rows]:
            for timed in _choices(w, self._times(w)):
                yield from self._endings(*self._partners(timed))


def _empty(value: object) -> bool:
    return value is None or value != value


def _repeated(rows, row):
    """The same step stands twice in one offer."""
    return any(
        q is not row and _after_creation(q) and offer(q) == offer(row) and _step(q[ACT]) == _step(row[ACT])
        for q in rows
    )


def _doubled(rows):
    """(offer, step) that stand more than once."""
    steps = Counter((offer(r), _step(r[ACT])) for r in rows if _of_offer(r) and offer(r))
    return {s for s, n in steps.items() if n > 1}


def _choices(rows, options):
    """`rows` with every combination of candidates, at most MANY."""
    for picked in islice(product(*options), MANY):
        out = list(rows)
        for i, r in picked:
            out[i] = r
        yield out


def worlds(rows: Sequence[Mapping], known: Dependencies) -> tuple[list, set]:
    """(possible logs, notes on what was repaired). An empty view has no traces to use."""
    rows = [dict(r) for r in rows]
    repair = _Repair(rows, known)
    if not rows:
        return [rows], repair.notes
    base, options = repair.copies(rows)
    out = []
    for picked in islice(product(*options), MANY):
        one = [*base, *picked]
        times = [t for t in map(when, one) if t is not None]
        repair.first, repair.last = (min(times), max(times)) if times else (None, None)
        for w in repair.logs(one) if times else [one]:
            out.append(w)
            if len(out) >= MANY:
                repair.note("cap", "")
                return out, repair.notes
    return out, repair.notes


def _judged(rows):
    """Closed-world verdicts, each without the restored events it may not rest on."""
    base = controls.sql(rows, True)
    made = [r for r in rows if r.get(WITNESS)]
    out, seen = dict(base), {}
    for code, need in NEED.items() if made else ():
        barred = frozenset(i for i, r in enumerate(made) if r[ACT] in need or r[WITNESS] in need)
        if not barred:
            continue
        if barred not in seen:
            drop = {id(made[i]) for i in barred}
            seen[barred] = controls.sql([r for r in rows if id(r) not in drop], True)
        got = seen[barred][code]
        circular = any(made[i][ACT] not in need for i in barred)
        # Only the barred event shows that the rule applies, so nothing is known.
        out[code] = UNK if circular and got == OFF != base[code] else got
    return out


def verdicts(rows: Sequence[Mapping], known: Dependencies) -> tuple[dict, set, list]:
    """(rule -> the verdict all possible logs share, or UNKNOWN; notes; first possible log)"""
    logs, notes = worlds(rows, known)
    each = [_judged(w) for w in logs]
    shared = {k: {v[k] for v in each} for k in RULES}
    return {k: next(iter(s)) if len(s) == 1 else UNK for k, s in shared.items()}, notes, logs[0]
