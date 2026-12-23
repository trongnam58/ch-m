"""How often the note beside a conclusion is right. Offline, D4 is never read.

A note is right when the clean, whole log of the same case gives the same status under the same
readings: HOLDS when no reading breaks the rule there, DEPENDS when the readings differ there,
LOG_ONLY when every reading breaks it there. UNSEEN claims nothing, so it is only counted.

Notes are counted on satisfied and violated, not on "does not apply", where almost no reading
matters. The conclusions of v9.0 are counted beside the notes in its own convention. They must equal
its published numbers: the layer only reads them.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import NamedTuple

import numpy as np

from v90 import evaluate, facts, gate
from v90.base import facts as facts89
from v90.base import rights
from v90.base.evaluate import DRAWS, SCOPES, SEED
from v90.base.gate import CONCLUDED
from v90.base.kg import READ
from v90.core.cohort import fold
from v90.core.graph import key
from v90.judge import judge, mend
from v90.logic.assumptions import BINARY, UNK

from . import layer, protocol, questions
from .layer import DEPENDS, HOLDS, LOG_ONLY, STATUSES, UNSEEN
from .questions import Question

SHARDS = 6
CLAIMS = (HOLDS, DEPENDS, LOG_ONLY)
USED = (HOLDS, DEPENDS)  # what a person may act on; LOG_ONLY only sends them to a document
COUNTS = (
    "pairs",
    "concluded",
    "wrong",
    "notes",
    "no note",
    *STATUSES,
    *(f"{s} wrong" for s in CLAIMS),
    *(f"{s} added" for s in USED),
    "named wrong",
)
SCOPE_OF = {family: scope for scope, families in SCOPES.items() for family in families}


class Setting(NamedTuple):
    world: facts.World
    book: Mapping[str, Question]
    gates: Sequence[gate.Gate]  # one per version, or the released one


def truths(world: facts.World, book: Mapping[str, Question]) -> dict[str, dict]:
    """case -> rule -> reading -> verdict on the clean, whole log. Rules with a reference only."""
    codes = sorted({c for q in book.values() for c in q.rules})
    return {
        c: layer.verdicts(book, rows, [k for k in codes if k in world.base.gold[c]])
        for c, rows in world.base.clean.items()
    }


def _conclusions(s: Setting, v: facts89.View, hidden: frozenset, codes: Sequence[str]) -> tuple[dict, dict]:
    """(rule -> what v9.0 concludes, rule -> note) for one view."""
    base = s.world.base
    g = fold(v.case) if len(s.gates) > 1 else 0
    known = s.world.known[v.case][g]
    found = judge(mend(v.rows, hidden, known), base.models[v.case][g])
    levels = {k: s.gates[g].level(found[k], v.access is not None) for k in codes}
    said = {k: verdict for k, (level, verdict, _) in levels.items() if level == CONCLUDED}
    return said, layer.qualify(s.book, v.rows, hidden, known, said)


def _tally(count: Counter, y: str, said: str, note: layer.Note | None, truth: Mapping, weight: int) -> None:
    if y in BINARY:
        count["pairs"] += weight
        if said in BINARY:
            count["concluded"] += weight
            count["wrong"] += weight * (said != y)
    if said not in BINARY:
        return  # "does not apply" is nearly always right and would flatter the notes
    if note is None:
        count["no note"] += weight
        return
    count["notes"] += weight
    count[note.status] += weight
    if note.status == UNSEEN:
        return
    real = layer.compare(y, [truth])
    wrong = note.status != real.status
    count[f"{note.status} wrong"] += weight * wrong
    if note.status in USED:  # v9.0 was right and the note still is not
        count[f"{note.status} added"] += weight * (wrong and layer.broken(said) == layer.broken(y))
    count["named wrong"] += weight * (note.status == DEPENDS and note.questions != real.questions)


def _shard(job: tuple) -> dict[tuple[str, str], Counter]:
    """(case, scope) -> counts."""
    s, situation, shard, shards = job
    base, book = s.world.base, s.book
    cases = sorted(base.clean if situation == "clean" else map(key, base.logs))[shard::shards]
    part = s.world._replace(base=base._replace(clean={c: base.clean[c] for c in cases}))
    truth, vocabulary = truths(part, book), base.policy.vocabulary | READ
    codes = sorted({c for q in book.values() for c in q.rules})
    out, last, said, notes = {}, None, {}, {}
    for v in facts89.views(base, situation, cases):
        if last is not v.rows:  # one view may count for several families
            hidden = rights.hidden(v.access, vocabulary) if v.access else frozenset()
            said, notes = _conclusions(s, v, hidden, codes)
            last = v.rows
        count = out.setdefault((v.case, SCOPE_OF[v.family]), Counter())
        for k, readings in truth[v.case].items():
            _tally(count, base.gold[v.case][k], said.get(k, UNK), notes.get(k), readings, v.weight)
    return out


def rates(row: Mapping[str, float]) -> dict[str, float | None]:
    """Shares of all notes, and the wrong share of each claim."""

    def rate(a, b):
        return float(row[a] / row[b]) if row[b] else None

    out = {"coverage": rate("concluded", "pairs"), "risk": rate("wrong", "concluded")}
    out |= {s: rate(s, "notes") for s in STATUSES}
    return (
        out
        | {f"{s} wrong": rate(f"{s} wrong", s) for s in CLAIMS}
        | {f"{s} added": rate(f"{s} added", s) for s in USED}
        | {"named wrong": rate("named wrong", DEPENDS)}
    )


def intervals(per_case: np.ndarray) -> dict[str, list | None]:
    """cases x COUNTS -> 95% interval of every rate, cases drawn again."""
    per_case = per_case[per_case.sum(1) > 0]
    if not len(per_case):
        return {}
    n = len(per_case)
    drawn = np.random.default_rng(SEED).multinomial(n, np.full(n, 1 / n), DRAWS) @ per_case
    all_ = [rates(dict(zip(COUNTS, r, strict=True))) for r in drawn]
    out = {}
    for name in all_[0]:
        x = [r[name] for r in all_ if r[name] is not None]
        out[name] = [float(q) for q in np.percentile(x, [2.5, 97.5])] if x else None
    return out


def order(world: facts.World, book: Mapping[str, Question]) -> dict:
    """Which question to ask first, on clean whole logs where the rule applies."""
    gold = world.base.gold
    tables = [t for c, rules in truths(world, book).items() for k, t in rules.items() if gold[c][k] in BINARY]
    sure = sum(layer.settled(t, frozenset()) for t in tables)
    broken = [t for t in tables if layer.broken(t[()])]
    return {
        "pairs": len(tables),
        "settled": sure,
        "first": sum(layer.settled(t, frozenset(protocol.FIRST)) for t in tables),
        "asked": [list(x) for x in layer.rank(tables)],
        "violations": len(broken),
        "violations under every reading": sum(all(layer.broken(v) for v in t.values()) for t in broken),
    }


def run(world: facts.World, gates: Sequence[gate.Gate], workers: int) -> dict:
    book = questions.load()
    setting = Setting(world, book, gates)
    jobs = [(setting, s, i, SHARDS) for s in ("noise", "clean") for i in range(SHARDS)]
    cases = {c: i for i, c in enumerate(sorted(world.base.clean))}
    table = np.zeros((len(cases), len(SCOPES), len(COUNTS)))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for part in pool.map(_shard, jobs):
            for (case, scope), count in part.items():
                table[cases[case], list(SCOPES).index(scope)] += [count[c] for c in COUNTS]
    scopes = {}
    for i, scope in enumerate(SCOPES):
        row = dict(zip(COUNTS, map(int, table[:, i].sum(0)), strict=True))
        scopes[scope] = {"counts": row, "rates": rates(row), "intervals": intervals(table[:, i])}
    return {"scopes": scopes, "order": order(world, book), "cases": len(cases)}


def unchanged(result: Mapping, published: Mapping) -> list[str]:
    """Where the conclusions differ from the metrics v9.0 published. Must be empty."""
    old, out = published["methods"]["broken"], []
    for scope, r in result["scopes"].items():
        for c in ("pairs", "concluded", "wrong"):
            now, then = r["counts"][c], old[scope][evaluate.PRIMARY][c]
            if now != then:
                out.append(f"{scope} {c} {now} thay vì {then}")
    return out
