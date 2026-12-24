"""C2: the 47 questions of the correlation table, five provisions each, 32 with an answer and 15 without.

python -B -X utf8 <this file>    offline, writes do_truy_xuat.json beside it. No threshold is set here.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))

from v10 import correlation, evidence, find, references  # noqa: E402
from v10.__main__ import _audit  # noqa: E402

FIVE, BUDGET = 5, 6000


def all_children(found: dict) -> dict:
    """The old way of the audit: cited parents stand for every child."""
    near = {u: set(v) for u, v in find._neighbours().items()}
    for a, b in references.pairs():
        for v in set(references.children(b)) & near.keys():
            if a in near and a != v:
                near[a].add(v)
                near[v].add(a)
    return {
        u: s + find.SHARE * max((found[v] for v in near[u]), default=0.0)
        for u, s in found.items()
    }


RANKS = {"BM25": dict, "KG": find.spread, "KG nối mọi khoản con": all_children}


def row(questions: dict, picks: dict) -> dict:
    key = {n: q for n, q in questions.items() if q["answer"]}
    some = correlation.chosen(key, {n: picks[n] for n in key})
    every = correlation.chosen(questions, picks)
    return {
        "đủ đáp án trên 32": sum(
            set(q["answer"]) <= set(picks[n]) for n, q in key.items()
        ),
        "32 câu": {k: round(some[k], 3) for k in ("precision", "recall", "f1")},
        "47 câu": {k: round(every[k], 3) for k in ("precision", "recall", "f1")},
        "trả lời khi khóa rỗng": f"{every['invented there']}/{every['without answer']}",
    }


def main() -> None:
    questions, out = correlation.load(), {}
    for arm, words in correlation.ARMS.items():
        base = {n: find.scores(words(q)) for n, q in questions.items()}
        out[arm] = {}
        for name, way in RANKS.items():
            five = {n: find.order(way(s))[:FIVE] for n, s in base.items()}
            packs = {n: evidence.gather(m, BUDGET) for n, m in five.items()}
            table = {n: evidence.by_table(m, BUDGET) for n, m in five.items()}
            out[arm][name] = row(questions, five) | {
                "ký tự gói căn cứ mỗi câu": round(
                    sum(p.end - p.start for ps in packs.values() for p in ps)
                    / len(packs)
                ),
                "bảng SQL cho cùng gói": packs == table,
            }
    found = {"mã": _audit(), "số khoản mỗi câu": FIVE, "kết quả": out}
    text = json.dumps(found, ensure_ascii=False, indent=1)
    (HERE / "do_truy_xuat.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
