"""KG1: does following links find more of the law? By how many links the answer is away. Offline.

Five provisions for each question. The words, the ranking formula and the budget are the same in every arm:

text       BM25 over the provisions, no links
KG 1       each provision also gets a share of its best neighbour, over the graph
table 1    the same by one SQL join over the same pairs
KG 2, table 2   the same once more, so two links away

Hops of a question: from the provision of its answer that the plain search ranks first, how many links to
the farthest of the others. The label is used for the grouping only, never by an arm. The labels are the
official correlation table, an indirect answer key: it says where the matter went and not what a reader
has to cite. A link of the graph is a citation or being beside each other in one article, so "one step" does
not mean that a cross-reference was needed. The groups "tham chiếu chéo" and "ngoại lệ" look at that apart.

The five provisions are what is compared. The evidence pack then follows the same links in every arm, the
text one too, so there is no arm without links at that level: v10/evidence.py compares packs. Cost is the
characters of the five provisions and of the pack. Time is the reordering only, once the words are scored. The
table is built and indexed once, as the graph is, and its building is given apart.
"""

import json
import sqlite3
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))

from lawkg import source
from v10 import bench, correlation, evidence, find, kg_control, references
from v10.__main__ import _audit

OUT = Path(__file__).with_name(sys.argv[1] if len(sys.argv) > 1 else "kg_luat.json")
FIVE, BUDGET = 5, 6000


def built():
    """The pairs in a table with an index, made once."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE near(unit TEXT, other TEXT)")
    db.executemany("INSERT INTO near VALUES(?, ?)", [(u, o) for u, near in find._neighbours().items() for o in near])
    db.execute("CREATE INDEX of_unit ON near(unit, other)")
    db.execute("CREATE TABLE score(unit TEXT PRIMARY KEY, s REAL)")
    return db


find._neighbours()  # the graph is in memory before anything is timed
START = time.perf_counter()
DB = built()
BUILDING = 1000 * (time.perf_counter() - START)


def table(found):
    """The join of kg_control._by_table over the table that is already there."""
    DB.execute("DELETE FROM score")
    DB.executemany("INSERT INTO score VALUES(?, ?)", found.items())
    return dict(DB.execute(
        "SELECT a.unit, a.s + ? * COALESCE(MAX(b.s), 0) FROM score a LEFT JOIN near n ON n.unit = a.unit "
        "LEFT JOIN score b ON b.unit = n.other GROUP BY a.unit", (find.SHARE,),
    ))  # fmt: skip


ARMS = {
    "tìm chữ": lambda s: s,
    "KG 1 bước": find.spread,
    "bảng 1 bước": table,
    "KG 2 bước": lambda s: find.spread(find.spread(s)),
    "bảng 2 bước": lambda s: table(table(s)),
}


def distance(start, goals):
    near, seen, queue = find._neighbours(), {start: 0}, deque([start])
    while queue:
        u = queue.popleft()
        for v in near.get(u, ()):
            if v not in seen:
                seen[v] = seen[u] + 1
                queue.append(v)
    return max((seen.get(g, 99) for g in goals), default=0)


def group(q, scores):
    answer = [a for a in q["answer"] if a in scores]
    if not q["answer"]:
        return "không có đáp án"
    if len(answer) < 2:
        return "một khoản, không cần liên kết"
    first = next(u for u in find.order(scores) if u in answer)
    n = distance(first, answer)
    return "một bước" if n == 1 else "hai bước trở lên" if n < 99 else "không nối được"


def limits():
    """Exceptions that name a point: does the reader keep the point, and does it reach every such clause?"""
    found = {(x.source, tuple(x.points), u) for u in references.texts() for x in references.limits(u)}
    return {"quan hệ ngoại lệ": len(found), "có ghi tới điểm": sum(bool(p) for _, p, _ in found)}


def measure(questions, words):
    base = {n: find.scores(words(q)) for n, q in questions.items()}
    groups = {}
    for n, q in questions.items():
        groups.setdefault(group(q, base[n]), []).append(n)
    apart = kg_control._groups(questions)
    groups |= {k: list(v) for k, v in apart.items() if k != "mọi câu có đáp án"}
    picks, spent = {}, {}
    for arm, way in ARMS.items():
        start = time.perf_counter()
        picks[arm] = {n: find.order(way(s))[:FIVE] for n, s in base.items()}
        spent[arm] = round(1000 * (time.perf_counter() - start) / len(base), 3)
    out = {"mili giây mỗi câu": spent, "nhóm": {}}
    for name, members in sorted(groups.items()):
        some = {n: questions[n] for n in members}
        rows = {}
        for arm in ARMS:
            mine = {n: picks[arm][n] for n in members}
            full = sum(set(questions[n]["answer"]) <= set(p) for n, p in mine.items())
            changed = sum(p != picks["tìm chữ"][n] for n, p in mine.items())
            packs = {n: evidence.gather(p, BUDGET) for n, p in mine.items()}
            size = sum(p.end - p.start for ps in packs.values() for p in ps) / len(members)
            five = sum(len(evidence.flat(source.texts()[u])) for p in mine.values() for u in p) / len(members)
            rows[arm] = {"đổi so với tìm chữ": changed, "ký tự của năm khoản": round(five), "ký tự gói thêm": round(size)}
            if name != "không có đáp án":
                rows[arm] |= {"đủ đáp án": full}
        if name != "không có đáp án":
            scored = bench.compared({a: {n: picks[a][n] for n in members} for a in ARMS}, some, "tìm chữ")
            for arm in ARMS:
                rows[arm] |= {"f1": round(scored[arm]["f1"], 3), "f1 hơn tìm chữ, 95%": scored[arm]["interval"]}
        out["nhóm"][name] = {"câu": len(members)} | rows
    out["bảng dựng sẵn = bảng của kg_control"] = all(table(s) == kg_control._by_table(s) for s in base.values())
    out["bảng = KG, mọi câu"] = {
        "1 bước": picks["KG 1 bước"] == picks["bảng 1 bước"], "2 bước": picks["KG 2 bước"] == picks["bảng 2 bước"],
    }  # fmt: skip
    return out


def main():
    if OUT.exists():
        raise SystemExit(f"{OUT} đã có.")
    questions = correlation.load()
    body = {
        "mã": _audit(),
        "mili giây dựng bảng, một lần": round(BUILDING, 3),
        "tìm khoản": {arm: measure(questions, words) for arm, words in correlation.ARMS.items()},
        "ngoại lệ của khoản đã biết": kg_control.exceptions(),
        "giới hạn tới điểm": limits(),
    }
    OUT.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(body, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
