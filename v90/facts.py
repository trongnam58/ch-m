"""Views of a cohort, repaired, judged and reduced to counted signatures.

Situations of v8.9 (clean logs, role views, benchmark errors F1 to F18, random damage) and
three more: outages (loss.py), planted violations (plant.py), and `lost`, which measures
each kind of outage. The benchmark and `lost` never train the model.

On dev everything mined is nested as in v8.9: version g of a view of a case in fold f uses
invariants and dependencies mined without folds f and g.

`checker` in a cell is the finding on the whole log as it stood when the breach answer is
due, so the answer a role view would hear can be scored on the same row.
"""

from collections import Counter
from collections.abc import Iterator, Mapping
from random import Random
from typing import NamedTuple

import numpy as np

from . import breach, loss, plant, repair
from .base import facts as facts89
from .base import gate as gate89
from .base import judge as judge89
from .base import noise, rights
from .base.facts import LIMITED, RANDOM, ROLE, WHOLE
from .base.gate import LABELS, SCORED
from .base.kg import READ
from .core.cohort import FOLDS, fold
from .core.graph import CREATE, key
from .judge import judge, mend, signature
from .logic.assumptions import NO, OFF

COPIES = 12  # random damages per case
LOST_COPIES = 2
OUTAGE, OUTAGE_LIMITED = ("outage", "random"), ("outage_limited", "random")
# view of a planted violation -> the natural situation whose weight it shares
PLANTED = {"whole": WHOLE, "role": ROLE, "damaged": RANDOM, "damaged_role": LIMITED}
NATURAL = (*PLANTED.values(), OUTAGE, OUTAGE_LIMITED)
CALIBRATE = {"whole": ([RANDOM], [OUTAGE]), "limited": ([ROLE], [LIMITED], [OUTAGE_LIMITED])}
MEASURED = ("clean", "noise", "plant", "lost")
TRAINING = ("random", "random_limited", "outage", "outage_limited")
FEW = 45  # a rule that applies to more cases is planted in a third of them
NOT_KEPT = -1


class World(NamedTuple):
    base: facts89.World
    known: Mapping  # case key -> dependencies per version


class View(NamedTuple):
    case: str
    family: tuple
    weight: int
    rows: list
    access: rights.Access | None
    whole: list | None = None  # the log behind a role view, when the checker is measured
    only: str | None = None  # the planted rule; its verdict on this log is a violation


class Table(NamedTuple):
    signatures: list
    cases: list
    families: list
    versions: list  # columns: signature, case, label, family, weight, checker signature


def dev() -> World:
    base = facts89.dev()
    nested = {}
    for f in range(FOLDS):
        for g in range(f, FOLDS):
            nested[f, g] = nested[g, f] = repair.mine(
                r for c, r in base.clean.items() if fold(c) not in (f, g)
            )
    return World(base, {c: [nested[fold(c), g] for g in range(FOLDS)] for c in base.clean})


# --- views ------------------------------------------------------------------------------


def _seen_by(rows, rng, policy):
    people = facts89.team(rows, policy)
    return facts89.limited(rows, rng.choice(people), policy) if people else (None, [])


def _clean(world, cases):
    for v in facts89.views(world, "clean", cases):
        yield View(*v, world.clean[v.case] if v.access else None)


def _noise(world, cases):
    """The same views as v8.9, each role view together with the log behind it."""
    for cid, uid, rows, families in facts89.benchmark(world, cases):
        people = facts89.team(rows, world.policy)
        access, seen = None, None
        if people:
            access, seen = facts89.limited(rows, facts89.pick("viewer" + uid, people), world.policy)
        for family, weight in families.items():
            yield View(cid, ("noise", family), weight, rows, None)
        for family, weight in families.items() if people else ():
            yield View(cid, ("both", family), weight, seen, access, rows)


def _damaged(world, situation, cases):
    kind, narrow = situation.removesuffix("_limited"), situation.endswith("_limited")
    damage, copies = (noise.corrupt, COPIES) if kind == "random" else (loss.outage, loss.COPIES)
    for cid in cases:
        for i in range(copies):
            rng, access = Random(f"{situation}/{cid}/{i}"), None
            rows = damage(world.clean[cid], rng)
            if narrow:
                access, rows = _seen_by(rows, rng, world.policy)
            if rows:
                yield View(cid, (situation, "random"), 1, rows, access)


def _lost(world, cases):
    for cid in cases:
        for kind, damage in loss.KINDS.items():
            for i in range(LOST_COPIES):
                rows = damage(world.clean[cid], Random(f"lost/{kind}/{cid}/{i}"))
                if rows:
                    yield View(cid, ("lost", kind), 1, rows, None)


def _planted(world, cases):
    events = plant.pool(world.clean.values())
    everyone = sorted(world.clean)
    for i, code in enumerate(SCORED):
        sound = [c for c in everyone if world.gold[c].get(code, NO) != NO]
        some = len(sound) > FEW
        for cid in sorted(set(sound).intersection(cases)):
            if some and int(cid[:6], 16) % 3 != i % 3:
                continue
            rng = Random(f"plant/{cid}/{code}")
            for how, rows in plant.broken(world.clean[cid], code, events, rng):
                bad = noise.corrupt(rows, rng)
                for name, log in (("whole", rows), ("damaged", bad)):
                    family = ("plant", f"{name}|{how}|{code}")
                    if log:
                        yield View(cid, family, 1, log, None, None, code)
                    access, seen = _seen_by(log, rng, world.policy)
                    name = "role" if name == "whole" else "damaged_role"
                    if seen:
                        yield View(cid, ("plant", f"{name}|{how}|{code}"), 1, seen, access, log, code)


def views(world: facts89.World, situation: str, cases: list) -> Iterator[View]:
    several = {"clean": _clean, "noise": _noise, "plant": _planted, "lost": _lost}
    if situation in several:
        return several[situation](world, cases)
    return _damaged(world, situation, cases)


# --- counting ---------------------------------------------------------------------------


def _reachable(same: frozenset, present: set) -> frozenset:
    """The dependencies an event on record or a restored one can call on."""
    names = present | {repair.APP, CREATE, repair.CREATED, "A_Cancelled", *repair.ENDS}
    while more := {b for a, partners, _ in same if a in names for b in partners} - names:
        names = names | more
    return frozenset(d for d in same if d[0] in names)


class _Judge:
    """Findings of one view under every version. Versions that share dependencies share the repair."""

    def __init__(self, world: World):
        self.world = world

    def __call__(self, case: str, rows: list, hidden: frozenset, versions: range) -> list[dict]:
        present = {repair.event_name(r) for r in rows}
        present |= {f"{n.split('/')[0]}/complete" for n in present if "/" in n}
        done, out = {}, []
        for g in versions:
            known = self.world.known[case][g]
            known = known._replace(same=_reachable(known.same, present))
            if known not in done:
                done[known] = mend(rows, hidden, known)
            found = judge(done[known], self.world.base.models[case][g])
            out.append({k: signature(f) for k, f in found.items()})
        return out


class _Judge89:
    """The published v8.9 findings, so both systems are scored on the same views."""

    def __init__(self, world: World):
        self.models = world.base.models

    def __call__(self, case: str, rows: list, hidden: frozenset, versions: range) -> list[dict]:
        seen = judge89.observe(rows, hidden)
        found = [judge89.judge(seen, self.models[case][g]) for g in versions]
        return [{k: gate89.signature(f) for k, f in one.items()} for one in found]


def _checked(look, v, versions, last):
    """The checker's findings behind a role view; `last` keeps the newest log.

    None where the service would never answer, because nothing in the view has a time.
    """
    end = breach.due(v.rows)
    if end is None:
        return None
    rows = breach.until(v.whole, end)
    same = (id(v.whole), len(rows))
    if last.get("log") != same:
        last.update(log=same, keep=v.whole, found=look(v.case, rows, frozenset(), versions))
    return last["found"]


def table(world: World, situation: str, shard: int = 0, shards: int = 1, old: bool = False) -> Table:
    """`old` judges with v8.9 and leaves the checker out."""
    base, look = world.base, (_Judge89 if old else _Judge)(world)
    # Clean logs measure every case, everything else the cases kept as raw logs.
    cases = sorted(base.clean if situation == "clean" else map(key, base.logs))[shard::shards]
    known = base.policy.vocabulary | READ
    signatures, families, where = {}, {}, {c: i for i, c in enumerate(cases)}
    count = len(next(iter(base.models.values())))
    cells = [Counter() for _ in range(count)]
    last, found, checker = None, [], {}

    def index(sig):
        return signatures.setdefault(sig, len(signatures))

    for v in views(base, situation, cases):
        # Only the fold's own version is ever read for a measured case that trains nothing.
        versions = [fold(v.case)] if count > 1 and situation in ("noise", "lost") else range(count)
        if last is not v.rows:  # the same view may count for several families
            hidden = rights.hidden(v.access, known) if v.access else frozenset()
            found, last = look(v.case, v.rows, hidden, versions), v.rows
        behind = _checked(look, v, versions, checker) if v.whole is not None and not old else None
        family = families.setdefault(v.family, len(families))
        gold = {v.only: NO} if v.only else base.gold[v.case]
        for i, g in enumerate(versions):
            for code, y in gold.items():
                other = index(behind[i][code]) if behind else NOT_KEPT
                cells[g][index(found[i][code]), where[v.case], LABELS.index(y), family, other] += v.weight
    rows = [[(*k[:4], w, k[4]) for k, w in c.items()] for c in cells]
    return Table(
        list(signatures), cases, list(families), [np.array(r, np.int32).reshape(-1, 6) for r in rows]
    )


def merge(tables: list) -> Table:
    """Also takes v8.9 tables, which have no checker column."""
    signatures, cases, families = {}, {}, {}
    parts = [[] for _ in tables[0].versions]

    def index(known, names):
        return np.array([known.setdefault(x, len(known)) for x in names], np.int32)

    for t in tables:
        s, c, f = index(signatures, t.signatures), index(cases, t.cases), index(families, t.families)
        s = np.r_[s, np.int32(NOT_KEPT)]  # so that NOT_KEPT maps to itself
        for part, a in zip(parts, t.versions, strict=True):
            other = a[:, 5] if a.shape[1] > 5 else np.full(len(a), NOT_KEPT)
            part.append(np.c_[s[a[:, 0]], c[a[:, 1]], a[:, 2], f[a[:, 3]], a[:, 4], s[other]])
    return Table(list(signatures), list(cases), list(families), [np.vstack(p) for p in parts])


# --- what the release model learns from ---------------------------------------------------


def broken(cells: np.ndarray, rule: np.ndarray, families: list) -> frozenset:
    """Rules with a violation on the clean whole logs of these cells."""
    hit = (cells[:, 3] == families.index(WHOLE)) & (cells[:, 2] == LABELS.index(NO))
    return frozenset(SCORED[i] for i in np.unique(rule[cells[hit, 0]]))


def masses(cells: np.ndarray, rule: np.ndarray, families: list) -> np.ndarray:
    """Weight of each cell in the fit.

    Every natural situation weighs the same. A planted rule gets the violation rate that
    its sound training cases cannot exclude (95% bound: 1 - 0.05^(1/n)), shared equally by
    its mechanisms.
    """
    s, _, y, family, w = cells[:, :5].T
    out, r = np.zeros(len(cells)), rule[s]
    for name in NATURAL:
        m = family == families.index(name)
        out[m] = w[m] / w[m].sum()
    real = y != LABELS.index(OFF)
    for view, natural in PLANTED.items():
        like = (family == families.index(natural)) & real
        for i, code in enumerate(SCORED):
            n = w[(family == families.index(WHOLE)) & real & (r == i)].sum()
            ids = [
                f
                for f, name in enumerate(families)
                if name[0] == "plant" and name[1].split("|")[::2] == [view, code]
            ]
            groups = [m for f in ids if (m := family == f).any()]
            for m in groups:
                share = out[like & (r == i)].sum() * (1 - 0.05 ** (1 / max(n, 1))) / len(groups)
                out[m] = share * w[m] / w[m].sum()
    return out


def calibration(families: list) -> dict:
    return {
        viewer: [[families.index(f) for f in group] for group in groups]
        for viewer, groups in CALIBRATE.items()
    }
