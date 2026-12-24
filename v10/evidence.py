"""What has to be read beside a provision, taken from the graph by what each relation means. Offline.

python -m v10.evidence        compares five ways to spend the same number of characters

The search keeps its five provisions. Beside them a pack is fetched: the exact points a provision leans
on, the sentences that may switch it off, what brings it back, and the definitions it uses. A citation
that only lists what still applies, or amends something, is no ground and is not fetched. Nothing is
added because it stands nearby. Every piece names its passage, the provision it is for and the reason.
"""

import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import NamedTuple

from lawkg import effects, source
from lawkg.document import flat

from . import RESULTS, VERSION, bench, correlation, find, references

LIMIT = "loại trừ"
# In the order they are fetched: what the rule is about, what stops it, what its words mean, what stands
# beside it, and last the citations whose effect no cue explains. Not knowing why is no reason to drop them.
ORDER = (
    effects.CONDITION, effects.RELIES, LIMIT, effects.OVERRIDES, effects.RESTORES, effects.EXCEPT,
    effects.DEFINES, effects.BESIDE, effects.CITES,
)  # fmt: skip
BUDGET = 6000  # characters of one pack


class Piece(NamedTuple):
    unit: str
    start: int
    end: int
    of: str  # the provision it is fetched for
    why: str
    point: str = ""

    @property
    def id(self) -> str:
        return f"{self.unit}@{self.start}-{self.end}"

    @property
    def words(self) -> str:
        return flat(source.texts()[self.unit])[self.start : self.end]


@source.per_law
def _spans() -> dict[str, dict[str, tuple[int, int]]]:
    """unit -> point -> (start, end). A point runs to the next one on its level."""
    out: dict[str, dict[str, tuple[int, int]]] = {}
    for n in source.policy()["policy"]["nodes"]:
        p = n["props"]
        if n["label"] in ("Point", "Subpoint", "Subsubpoint"):
            out.setdefault(p["unit"], {})[n["id"].removeprefix(p["unit"])] = (p["start"], p["end"])
        elif marks := p.get("point_offsets"):
            starts = sorted((at, f"({k.strip('()')})") for k, at in marks.items())
            ends = [at - 1 for at, _ in starts[1:]] + [len(flat(p.get("text", "")))]
            held = out.setdefault(n["id"], {})
            for (at, k), end in zip(starts, ends, strict=True):
                held.setdefault(k, (at, end))
    return out


def _units(target: str) -> list[str]:
    return [target] if source.texts()[target].strip() else references.children(target)


def _cited(x: effects.Link) -> Iterable[Piece]:
    """The points a citation names, or the provision when it names none."""
    for unit in _units(x.target):
        text, known = flat(source.texts()[unit]), _spans().get(unit, {})
        exact = [(p, known[p]) for p in x.points if p in known]
        for p, (a, b) in exact or [("", (0, len(text)))]:
            yield Piece(unit, a, b, x.source, x.effect, p)


def _limits(clause: str) -> Iterable[Piece]:
    for x in references.limits(clause):
        at = flat(source.texts()[x.source]).find(x.quote)
        yield Piece(x.source, at, at + len(x.quote), clause, LIMIT)


@source.per_law
def relations() -> tuple[Piece, ...]:
    """Every piece any provision may need: one row for each relation. The graph walk and the table of the
    comparison below read these same rows."""
    found = [p for x in references.links() if x.inside and x.effect in ORDER for p in _cited(x)]
    found += [p for u in source.texts() if not u.startswith("Annex") for p in _limits(u)]
    return tuple(dict.fromkeys(p for p in found if p.unit != p.of))


@source.per_law
def _by_clause() -> dict[str, list[Piece]]:
    out: dict[str, list[Piece]] = {}
    for p in relations():
        out.setdefault(p.of, []).append(p)
    return out


def _rank(p: Piece, mains: Sequence[str]) -> tuple:
    return ORDER.index(p.why), mains.index(p.of), p.unit, p.start, p.end


def _within(found: Iterable[Piece], mains: Sequence[str], budget: int) -> list[Piece]:
    """The first pieces that fit. Words of a main provision, or taken once, are not paid for again."""
    out, seen, used = [], set(), 0
    for p in found:
        size = p.end - p.start
        if p.unit in mains or (p.unit, p.start, p.end) in seen or used + size > budget:
            continue
        seen.add((p.unit, p.start, p.end))
        out.append(p)
        used += size
    return out


def gather(mains: Sequence[str], budget: int = BUDGET) -> list[Piece]:
    """The pack for these provisions, in the order of ORDER."""
    found = [p for u in mains for p in _by_clause().get(u, ())]
    return _within(sorted(found, key=lambda p: _rank(p, mains)), mains, budget)


# --- the comparison ---------------------------------------------------------------------------


def by_table(mains: Sequence[str], budget: int) -> list[Piece]:
    """`gather` as one query over a table with the same rows."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE piece(unit TEXT, a INT, b INT, of TEXT, why TEXT, point TEXT, kind INT)")
    db.executemany(
        "INSERT INTO piece VALUES(?, ?, ?, ?, ?, ?, ?)", [(*p, ORDER.index(p.why)) for p in relations()]
    )
    db.execute("CREATE TABLE main(unit TEXT, place INT)")
    db.executemany("INSERT INTO main VALUES(?, ?)", [(u, i) for i, u in enumerate(mains)])
    rows = db.execute(
        "SELECT p.unit, p.a, p.b, p.of, p.why, p.point FROM piece p JOIN main m ON m.unit = p.of "
        "ORDER BY p.kind, m.place, p.unit, p.a, p.b, p.rowid"
    ).fetchall()
    db.close()
    return _within((Piece(*r) for r in rows), mains, budget)


def _wholes(units: Iterable[str], mains: Sequence[str], budget: int) -> list[Piece]:
    whole = (Piece(u, 0, len(flat(source.texts()[u])), "", "") for u in units if source.texts()[u].strip())
    return _within(whole, mains, budget)


def ways() -> dict[str, Callable[[Mapping[str, float], Sequence[str], int], list[Piece]]]:
    """name -> how it spends the budget once the five provisions are chosen."""

    def near(mains: Sequence[str]) -> list[str]:
        cited = [x.target for u in mains for x in references.of(u) if x.inside]
        beside = [v for u in mains for v in sorted(find._neighbours()[u])]
        return list(dict.fromkeys([*(c for t in cited for c in _units(t)), *beside]))

    return {
        "BM25 đọc tiếp": lambda s, m, b: _wholes(find.order(s), m, b),
        "KG cộng điểm lân cận": lambda s, m, b: _wholes(find.order(find.spread(s)), m, b),
        "KG nối mọi khoản liên quan": lambda s, m, b: _wholes(near(m), m, b),
        "KG chọn lọc": lambda s, m, b: gather(m, b),
        "bảng SQL cùng quan hệ": lambda s, m, b: by_table(m, b),
    }


def _reached(answer: Sequence[str], mains: Sequence[str], pack: Sequence[Piece]) -> tuple[int, int]:
    """(answers of which some words were fetched, answers fetched whole)"""
    size = {u: len(flat(source.texts()[u])) for u in answer}
    some = {p.unit for p in pack}
    whole = {p.unit for p in pack if p.unit in size and p.end - p.start == size[p.unit]}
    return len(set(answer) & ({*mains} | some)), len(set(answer) & ({*mains} | whole))


def compare(budget: int = BUDGET) -> dict:
    """The five provisions are those of BM25 in every way. The key says which provisions answer."""
    questions, out = correlation.load(), {}
    key = {n: q["answer"] for n, q in questions.items() if q["answer"]}
    for arm, words in correlation.ARMS.items():
        base = {n: find.scores(words(q)) for n, q in questions.items()}
        mains = {n: find.order(s)[: bench.BUDGET] for n, s in base.items()}
        rows = {"chỉ năm khoản": lambda s, m, b: []} | ways()
        for name, spend in rows.items():
            packs = {n: spend(base[n], mains[n], budget) for n in questions}
            hits = {n: _reached(a, mains[n], packs[n]) for n, a in key.items()}
            chars = [sum(p.end - p.start for p in packs[n]) for n in questions]
            out.setdefault(arm, {})[name] = {
                "questions": len(key),
                "every answer reached": sum(h[0] == len(set(key[n])) for n, h in hits.items()),
                "every answer whole": sum(h[1] == len(set(key[n])) for n, h in hits.items()),
                "answers reached": sum(h[0] for h in hits.values()),
                "answers whole": sum(h[1] for h in hits.values()),
                "answers": sum(len(set(a)) for a in key.values()),
                "pieces a question": sum(len(p) for p in packs.values()) / len(packs),
                "characters a question": sum(chars) / len(chars),
                "characters beside the five": sum(
                    sum(len(flat(source.texts()[u])) for u in m) for m in mains.values()
                ) / len(mains),
                "packs on empty keys": sum(bool(packs[n]) for n in questions if n not in key),
            }  # fmt: skip
        same = all(gather(m, budget) == by_table(m, budget) for m in mains.values())
        out[arm]["graph and table fetch the same"] = same
    return out


def main() -> int:
    from v90 import output

    found = {
        "version": VERSION,
        "status": "diagnosis on questions seen before; no threshold was tuned and no test of difference is made",
        "budget": BUDGET,
        "ranking of five": correlation.measure(None),
        "packs": {str(b): compare(b) for b in (BUDGET // 2, BUDGET, BUDGET * 2)},
    }
    (RESULTS / "evidence").mkdir(parents=True, exist_ok=True)
    output.write_json(RESULTS / "evidence" / "metrics.json", found)
    print(json.dumps(found["packs"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
