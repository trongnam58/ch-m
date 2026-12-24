"""What does the graph add? Finding provisions and finding their exceptions, measured apart. Offline.

python -m v10.kg_control

Three ways get the same input: plain text search, a relational table with the same relations as the
graph, and the graph. Where table and graph agree, the gain belongs to the relations and not to the
form they are stored in.
"""

import json
import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import RESULTS, bench, correlation, find, references

GOLD = Path(__file__).with_name("exceptions.json")
TEXT, TABLE, GRAPH = WAYS = ("tìm chữ", "bảng cùng quan hệ", "KG")
NEGATIVE = "directive member state may determine only article shall not apply exempt credit agreement"


def _by_table(found: Mapping[str, float]) -> dict[str, float]:
    """`find.spread` as one join over a table of pairs."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE near(unit TEXT, other TEXT)")
    db.execute("CREATE TABLE score(unit TEXT PRIMARY KEY, s REAL)")
    pairs = [(u, o) for u, others in find._neighbours().items() for o in others]
    db.executemany("INSERT INTO near VALUES(?, ?)", pairs)
    db.executemany("INSERT INTO score VALUES(?, ?)", found.items())
    rows = db.execute(
        "SELECT a.unit, a.s + ? * COALESCE(MAX(b.s), 0) FROM score a LEFT JOIN near n ON n.unit = a.unit "
        "LEFT JOIN score b ON b.unit = n.other GROUP BY a.unit",
        (find.SHARE,),
    ).fetchall()
    db.close()
    return dict(rows)


def _groups(questions: Mapping) -> dict[str, dict]:
    """Questions whose answer leans on another provision, or has an exception of its own article."""
    cited = references.pairs()

    def crossed(q: Mapping) -> bool:
        answer = set(q["answer"])
        return len({references.article(a) for a in answer}) > 1 or any(
            s in answer and t and references.article(t) != references.article(s) for s, t in cited
        )

    def limited(q: Mapping) -> bool:
        return any(
            not x.source.startswith(("Art2(", "Art30")) for a in q["answer"] for x in references.limits(a)
        )

    answered = {n: q for n, q in questions.items() if q["answer"]}
    return {
        "mọi câu có đáp án": answered,
        "có tham chiếu chéo": {n: q for n, q in answered.items() if crossed(q)},
        "không tham chiếu chéo": {n: q for n, q in answered.items() if not crossed(q)},
        "đáp án có ngoại lệ riêng": {n: q for n, q in answered.items() if limited(q)},
    }


def retrieval() -> dict:
    out: dict = {}
    for arm, words in correlation.ARMS.items():
        for group, questions in _groups(correlation.load()).items():
            found: dict[str, dict] = {w: {} for w in WAYS}
            for n, q in questions.items():
                base = find.scores(words(q))
                for way, s in zip(WAYS, (base, _by_table(base), find.spread(base)), strict=True):
                    found[way][n] = find.order(s)[: bench.BUDGET]
            out.setdefault(arm, {})[group] = {"questions": len(questions)} | bench.compared(
                found, questions, TEXT
            )
    return out


def _exception_rows() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE limits(unit TEXT, source TEXT)")
    rows = {(u, x.source) for u in references.texts() for x in references.limits(u) if x.source != u}
    db.executemany("INSERT INTO limits VALUES(?, ?)", sorted(rows))
    return db


def exceptions() -> dict:
    """For a clause that is already known: which provisions can take a contract out of it?"""
    gold, db = json.loads(GOLD.read_text(encoding="utf-8")), _exception_rows()
    totals = {w: [0, 0] for w in WAYS}
    for unit, answer in gold["answers"].items():
        title = f"{NEGATIVE} {references.texts()[unit][:200]}"
        said = {
            TEXT: [u for u in find.rank(title) if u != unit][: len(answer)],  # told how many there are
            TABLE: [s for (s,) in db.execute("SELECT source FROM limits WHERE unit = ?", (unit,))],
            GRAPH: sorted({x.source for x in references.limits(unit)} - {unit}),
        }
        for way, units in said.items():
            totals[way][0] += len(set(units) & set(answer))
            totals[way][1] += len(units)
    db.close()
    wanted = sum(map(len, gold["answers"].values()))
    return {
        "clauses": len(gold["answers"]),
        "wanted": wanted,
        "label": gold["how"],
        "ways": {
            w: {"right": hit, "said": said, "f1": 2 * hit / (said + wanted)}
            for w, (hit, said) in totals.items()
        },
    }


def markdown(result: Mapping) -> str:
    from v90.base.report import table

    lines = [
        "# KG so với bảng cùng quan hệ và tìm chữ",
        "Ngoại tuyến, cùng câu hỏi, mỗi câu nhiều nhất 5 khoản.",
    ]
    for arm, groups in result["retrieval"].items():
        rows = []
        for group, x in groups.items():
            for w in WAYS:
                low, high = x[w]["interval"]
                gap = f"{x[w][f'f1 over {TEXT}']:+.3f} ({low:+.3f}, {high:+.3f})"
                cells = (
                    f"{x[w]['any']}/{x['questions']}",
                    f"{x[w]['every']}/{x['questions']}",
                    f"{x[w]['f1']:.3f}",
                )
                rows.append((group, w, *cells, gap))
        head = ("Nhóm câu", "Cách", "Trúng một", "Đủ mọi đáp án", "F1", "F1 hơn tìm chữ (95%)")
        lines.append(f"## Tìm khoản · {arm}\n\n" + table(head, rows))
    x = result["exceptions"]
    rows = [
        (w, f"{v['right']}/{x['wanted']}", str(v["said"]), f"{v['f1']:.3f}") for w, v in x["ways"].items()
    ]
    lines.append(
        f"## Tìm ngoại lệ của khoản đã biết · {x['clauses']} khoản\n\n"
        + table(("Cách", "Đúng", "Đã nêu", "F1"), rows)
        + "\n\nBảng và KG chép từ cùng một bộ đọc tham chiếu, nên hai dòng đó bằng nhau theo cách dựng."
        + f"\n\nNguồn nhãn: {x['label']}"
    )
    return "\n\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    from .__main__ import _audit, _write

    result = {"audit": _audit(), "retrieval": retrieval(), "exceptions": exceptions()}
    _write(RESULTS / "kg_control" / "metrics.json", result)
    text = markdown(result)
    (RESULTS / "kg_control" / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
