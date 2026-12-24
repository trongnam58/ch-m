"""Does the next step settle the check? Offline, on cases whose clean log is known.

A view is damaged, v9.0 judges it, and every check it leaves open gets a request. The request is
then fulfilled from the clean log: exactly the records it names come back, nothing else. It helped
if the plain SQL control now gives the verdict of the clean log. A person who may not see the
evidence is routed first, which counts as a request; the role that receives the case then makes its own.

Four ways to ask are compared on the same open checks:
chosen      the first step of actions.py
fixed       always the record of the step the rule needs, whatever the reason
habit       for each rule the one record that settled most checks on dev. On dev itself this has
            seen the answers, so there it is flattered
everything  every record the rule reads

The last three open records without asking whether the person may see them. No person took part,
so this measures requests, not minutes. The verdict of the clean log is a technical target, not a
finding of law.
"""

import json
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from typing import NamedTuple

import numpy as np

from openlaw import questions
from openlaw.questions import Question
from v90 import facts, gate, loss, repair
from v90.base import facts as facts89
from v90.base import noise, rights
from v90.base.evaluate import DRAWS, SEED
from v90.base.gate import CONCLUDED
from v90.base.kg import READ, Knowledge
from v90.core.cohort import fold
from v90.core.graph import ACT, CREATE
from v90.core.sql import UNK, sql, visible
from v90.logic.assumptions import NO, activities

from . import absence, actions
from .actions import ROUTE, Look, Step

DAMAGE: Mapping[str, Callable] = {"edits": noise.corrupt, "outage": loss.outage}
WAYS = ("chosen", "fixed", "habit", "everything")
HABIT = Path(__file__).with_name("habit.json")
VIEWERS = ("whole", "limited")
SHARDS = 6
COUNTS = (
    "views",
    "checks",
    "concluded",
    "open",
    "already right",  # the plain control on the damaged log, before any request
    "first routed",
    *(f"{w} {x}" for w in WAYS for x in ("asked", "merged", "settled")),
    "confirm",
    "confirm right",
    "policy",
)


class Setting(NamedTuple):
    world: facts.World
    gates: Sequence[gate.Gate]
    book: Mapping[str, Question]
    habit: Mapping[str, str]  # rule -> activity type


def restored(rows: Sequence[Mapping], clean: Sequence[Mapping], steps: Sequence[Step]) -> list:
    """The log after these requests: the named records as the clean log has them."""
    opened = {a for s in steps for a in s.what}
    return visible([*(r for r in rows if r[ACT] not in opened), *(r for r in clean if r[ACT] in opened)])


def _fixed(code: str) -> list[Step]:
    needed = sorted(repair.NEED.get(code, ())) or sorted(activities(code))
    return [Step(actions.FIND_RECORD, (a,), (), (code,)) for a in needed]


def _everything(code: str) -> list[Step]:
    return [Step(actions.CHECK_RECORD, (a,), (), (code,)) for a in sorted(activities(code) | {CREATE})]


class _Judge:
    def __init__(self, s: Setting, case: str):
        base = s.world.base
        g = fold(case) if len(s.gates) > 1 else 0
        self.parts = s.world.known[case][g], base.models[case][g], s.gates[g], s.book
        self.policy, self.vocabulary = base.policy, base.policy.vocabulary | READ
        self.graph, self.book, self.habit = Knowledge(base.policy), s.book, s.habit

    def look(self, rows: Sequence[Mapping], access: rights.Access | None) -> Look:
        hidden = rights.hidden(access, self.vocabulary) if access else frozenset()
        return actions.look(rows, hidden, *self.parts)

    def steps(self, view: Look, code: str) -> list[Step]:
        return actions.steps(view, code, self.graph, self.book)

    def role(self, name: str) -> rights.Access:
        types = None if name == rights.AUDITOR else self.policy.roles[name]
        return rights.Access("", name, rights.HANDLE, types)


def _routed(j: _Judge, rows: Sequence[Mapping], code: str, step: Step, seen: dict) -> list[Step]:
    """What the receiving role asks next. Nothing, when v9.0 already concludes from what it sees."""
    name = step.what[0]
    if name not in seen:
        access = j.role(name)
        seen[name] = j.look(rights.view(rows, access), access)
    return [] if seen[name].levels[code][0] == CONCLUDED else j.steps(seen[name], code)[:1]


def tally(j: _Judge, damaged: list, access, clean: list, gold: Mapping[str, str]) -> Counter:
    rows = rights.view(damaged, access) if access else damaged
    view, count, seen = j.look(rows, access), Counter(views=1), {}
    plain = sql(damaged, True)
    requests: dict[str, list[Step]] = {w: [] for w in WAYS}
    for code, y in gold.items():
        level = view.levels[code][0]
        found = j.steps(view, code)
        count["checks"] += 1
        if level == CONCLUDED:
            count["concluded"] += 1
            count["policy"] += any(s.kind == actions.ASK_POLICY for s in found)
            sure = any(s.kind == actions.CONFIRM for s in found)
            count["confirm"] += sure
            count["confirm right"] += sure and y == NO
            continue
        count["open"] += 1
        count["already right"] += plain[code] == y
        asked = found[:1]
        if asked[0].kind == ROUTE:
            count["first routed"] += 1
            asked = asked + _routed(j, damaged, code, asked[0], seen)
        habit = [Step(actions.FIND_RECORD, (j.habit[code],), (), (code,))]
        ways = (asked, _fixed(code), habit, _everything(code))
        for way, steps in zip(WAYS, ways, strict=True):
            now = sql(restored(damaged, clean, [s for s in steps if s.kind != ROUTE]), True)[code]
            count[f"{way} settled"] += now == y and now != UNK
            count[f"{way} asked"] += len(steps)
            requests[way] += steps
    for way, steps in requests.items():
        count[f"{way} merged"] += len(actions.merged(steps))
    return count


def _views(s: Setting, situation: str, cases: Sequence[str]) -> Iterator[tuple]:
    base = s.world.base
    for case in cases:
        rng = Random(f"v10/{situation}/{case}")
        rows = DAMAGE[situation](base.clean[case], rng)
        if not rows:
            continue
        yield case, "whole", rows, None
        if people := facts89.team(rows, base.policy):
            yield (case, "limited", rows, rights.decide(base.policy, rng.choice(people), rights.HANDLE, rows))


def _shard(job: tuple) -> dict[tuple[str, str, str], Counter]:
    s, situation, shard = job
    out: dict[tuple, Counter] = {}
    for case, viewer, rows, access in _views(s, situation, sorted(s.world.base.clean)[shard::SHARDS]):
        found = tally(_Judge(s, case), rows, access, s.world.base.clean[case], s.world.base.gold[case])
        out.setdefault((case, situation, viewer), Counter()).update(found)
    return out


def rates(c: Mapping[str, float]) -> dict[str, float | None]:
    def share(a: str, b: str) -> float | None:
        return float(c[a] / c[b]) if c[b] else None

    out = {"open": share("open", "checks"), "confirm right": share("confirm right", "confirm")}
    out["already right"] = share("already right", "open")
    for w in WAYS:
        out[f"{w} settled"] = share(f"{w} settled", "open")
        out[f"{w} per view"] = share(f"{w} merged", "views")
    for w in ("fixed", "habit"):
        more, fewer = (c["chosen settled"] - c[f"{w} settled"], c[f"{w} merged"] - c["chosen merged"])
        out[f"settled more than {w}"] = float(more / c["open"]) if c["open"] else None
        out[f"requests fewer than {w}"] = float(fewer / c["views"]) if c["views"] else None
    return out


def intervals(per_case: np.ndarray) -> dict[str, list | None]:
    n = len(per_case)
    drawn = np.random.default_rng(SEED).multinomial(n, np.full(n, 1 / n), DRAWS) @ per_case
    found = [rates(dict(zip(COUNTS, r, strict=True))) for r in drawn]
    out = {}
    for name in found[0]:
        x = [r[name] for r in found if r[name] is not None]
        out[name] = [float(q) for q in np.percentile(x, [2.5, 97.5])] if x else None
    return out


# --- the reason a step is not on record -----------------------------------------------------


def _absences(job: tuple) -> Counter:
    """(kind of loss, what absence.py says, was the step on the clean log) -> times"""
    s, shard = job
    out: Counter = Counter()
    needed = sorted({a for acts in repair.NEED.values() for a in acts} - {CREATE})
    for case in sorted(s.world.base.clean)[shard::SHARDS]:
        clean = s.world.base.clean[case]
        known = s.world.known[case][fold(case) if len(s.gates) > 1 else 0]
        for kind, damage in loss.KINDS.items():
            rows = damage(clean, Random(f"v10/absence/{kind}/{case}"))
            offers = list(
                dict.fromkeys(filter(None, (repair.offer(r) for r in rows if r[ACT].startswith("O_"))))
            )
            for act in needed:
                for o in offers if act.startswith("O_") else [None]:
                    if (why := absence.explain(rows, (act,), o, known)) is not None:
                        there = any(r[ACT] == act and o in (None, repair.offer(r)) for r in clean)
                        out[kind, why, there] += 1
    return out


def _useful(job: tuple) -> Counter:
    """(rule, activity type) -> open checks on whole damaged logs that this one record settles"""
    s, situation, shard = job
    out: Counter = Counter()
    for case, _, rows, access in _views(s, situation, sorted(s.world.base.clean)[shard::SHARDS]):
        if access is not None:
            continue
        view, clean = _Judge(s, case).look(rows, None), s.world.base.clean[case]
        for code, y in s.world.base.gold[case].items():
            if view.levels[code][0] == CONCLUDED:
                continue
            for a in sorted(activities(code) | {CREATE}):
                step = Step(actions.FIND_RECORD, (a,))
                out[code, a] += sql(restored(rows, clean, [step]), True)[code] == y
    return out


def habits(world: facts.World, gates: Sequence[gate.Gate], workers: int) -> dict[str, str]:
    """The most useful record of each rule, learned once on dev and written to HABIT."""
    s, found = Setting(world, gates, questions.load(), {}), Counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for part in pool.map(_useful, [(s, d, i) for d in DAMAGE for i in range(SHARDS)]):
            found.update(part)
    return {
        k: max((a for c, a in found if c == k), key=lambda a: (found[k, a], a))
        for k in sorted({c for c, _ in found})
    }


NAMES = [(d, v) for d in DAMAGE for v in VIEWERS]


def count(
    world: facts.World, gates: Sequence[gate.Gate], pool: ProcessPoolExecutor
) -> tuple[np.ndarray, Counter]:
    """(cases x situations x COUNTS, what absence.py said)"""
    s = Setting(world, gates, questions.load(), json.loads(HABIT.read_text(encoding="utf-8")))
    cases = {c: i for i, c in enumerate(sorted(world.base.clean))}
    table, lost = np.zeros((len(cases), len(NAMES), len(COUNTS))), Counter()
    missing = [pool.submit(_absences, (s, i)) for i in range(SHARDS)]
    for part in pool.map(_shard, [(s, d, i) for d in DAMAGE for i in range(SHARDS)]):
        for (case, situation, viewer), c in part.items():
            table[cases[case], NAMES.index((situation, viewer))] += [c[x] for x in COUNTS]
    for f in missing:
        lost.update(f.result())
    return table, lost


def summary(table: np.ndarray, lost: Counter) -> dict:
    scopes = {}
    for i, name in enumerate(NAMES):
        row = dict(zip(COUNTS, map(int, table[:, i].sum(0)), strict=True))
        scopes[" ".join(name)] = {"counts": row, "rates": rates(row), "intervals": intervals(table[:, i])}
    absences = [[*k, n] for k, n in sorted(lost.items())]
    return {"cases": len(table), "scopes": scopes, "absence": absences}
