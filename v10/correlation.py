"""An answer key nobody in this project made: the correlation table of Directive (EU) 2023/2225.

python -m v10.correlation build 32023L2225.html     offline, from the page of the EU Publications Office
python -m v10.correlation measure [--confirm-external]

The new directive replaces 2008/48/EC. Its Annex IV says which old provision each new one comes
from, and which new ones have no predecessor. A heading of the new directive is the question, the
old provisions are the answer. New matter tests whether a search can say "nothing here".
"""

import argparse
import html
import json
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from . import find, references

FILE = Path(__file__).with_name("correlation.json")
SOURCE = "https://publications.europa.eu/resource/celex/32023L2225"
KS = (1, 3, 5, 10)
CALLS = 300


def _plain(fragment: str) -> str:
    return references.flat(html.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def _table(page: str) -> list[tuple[str, str]]:
    annex = page[page.lower().rfind("correlation table") :]
    rows = [
        [_plain(c) for c in re.findall(r"<td.*?</td>", row, re.DOTALL)]
        for row in re.findall(r"<tr.*?</tr>", annex, re.DOTALL)
    ]
    return [(r[0], r[1]) for r in rows if len(r) == 2 and r[0] != "Directive 2008/48/EC"]


def _articles(page: str) -> dict[str, tuple[str, str]]:
    """number -> (heading, first paragraph)"""
    out = {}
    for part in re.split(r'(?=<p[^>]*class="oj-ti-art")', page)[1:]:
        number = re.search(r"Article\s+(\d+)", _plain(part[:400]))
        heading = re.search(r'<p[^>]*class="oj-sti-art".*?</p>', part, re.DOTALL)
        body = re.search(r'<p[^>]*class="oj-normal".*?</p>', part, re.DOTALL)
        if number and heading and body:
            out[number.group(1)] = (_plain(heading.group()), _plain(body.group()))
    return out


def _units(old: str) -> list[str]:
    """Units of 2008/48/EC as adopted. Provisions inserted later are not in the graph."""
    out = []
    for c in references.citations("Art0", old):
        if (unit := references.node(c.target)) is not None and (unit == c.target or "(" in c.target):
            out += [unit] if references.texts()[unit].strip() else references.children(unit)
    return list(dict.fromkeys(out))


def build(page: str) -> dict:
    rows, questions = _table(page), {}
    for number, (heading, lead) in _articles(page).items():
        old = [
            a
            for a, b in rows
            if any(c.target.split("(")[0] == f"Art{number}" for c in references.citations("Art0", b))
        ]
        named = [a for a in old if re.search(r"\d", a)]
        answer = list(dict.fromkeys(u for a in named for u in _units(a)))
        if named and not answer:
            continue  # comes from a provision added to the old directive after 2008
        questions[number] = {"heading": heading, "lead": lead, "answer": answer}
    return {"source": SOURCE, "table": [list(r) for r in rows], "questions": questions}


def load() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))["questions"]


def recall(found: Sequence[str], answer: Sequence[str], k: int) -> float:
    """Share of all answers among the first k. Below 1 for certain when there are more than k."""
    return len(set(found[:k]) & set(answer)) / len(answer)


def ranking(questions: Mapping, ask: Callable[[Mapping], Mapping[str, float]]) -> dict:
    """Over the questions with an answer: any answer, every answer, the mean share of answers among
    the first k, and `capped`, the share of as many answers as fit in k. Over both kinds: how often the best score is lower where there is none."""
    best = {n: max(ask(q).values(), default=0.0) for n, q in questions.items()}
    found = {n: find.order(ask(q)) for n, q in questions.items()}
    key = {n: q["answer"] for n, q in questions.items() if q["answer"]}
    empty = [n for n in questions if n not in key]
    pairs = [(best[a], best[e]) for a in key for e in empty]
    return {
        "questions": len(key),
        "without answer": len(empty),
        "any": {k: sum(recall(found[n], a, k) > 0 for n, a in key.items()) for k in KS},
        "every": {k: sum(recall(found[n], a, k) == 1 for n, a in key.items()) for k in KS},
        "recall": {k: sum(recall(found[n], a, k) for n, a in key.items()) / len(key) for k in KS},
        "capped": {
            k: sum(recall(found[n], a, k) * len(a) / min(k, len(a)) for n, a in key.items()) / len(key)
            for k in KS
        },
        "tells apart": sum((a > e) + 0.5 * (a == e) for a, e in pairs) / len(pairs),
    }


def chosen(questions: Mapping, picks: Mapping[str, Sequence[str] | None]) -> dict:
    """The model's sets against the key, over every question. A provision given where the key has
    none counts against precision. A refused reply counts as no answer given."""
    given = {n: set(picks[n] or ()) for n in questions}
    key = {n: set(q["answer"]) for n, q in questions.items()}
    empty = [n for n, a in key.items() if not a]
    hits, said = (sum(len(given[n] & key[n]) for n in questions), sum(map(len, given.values())))
    wanted = sum(map(len, key.values()))
    return {
        "precision": hits / said if said else None,
        "recall": hits / wanted,
        "f1": 2 * hits / (said + wanted),
        "answered without a hit": sum(bool(a) and not given[n] & a for n, a in key.items()),
        "without answer": len(empty),
        "invented there": sum(bool(given[n]) for n in empty),
        "refused": sum(p is None for p in picks.values()),
    }


ARMS = {
    "heading": lambda q: q["heading"],
    "heading and first paragraph": lambda q: f"{q['heading']} {q['lead']}",
}


def measure(client: object | None) -> dict:
    questions, out = load(), {}
    for name, words in ARMS.items():
        out[name] = {
            "BM25": ranking(questions, lambda q, words=words: find.scores(words(q))),
            "BM25 + KG": ranking(questions, lambda q, words=words: find.spread(find.scores(words(q)))),
        }
        if client is not None:
            picks = {n: find.choose(client, words(q)) for n, q in questions.items()}
            units = {n: None if p is None else [x["unit"] for x in p] for n, p in picks.items()}
            out[name]["LLM"] = chosen(questions, units)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    from v90 import output
    from v90.base.llm import Client, ServiceError

    from . import RESULTS

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=("build", "measure"))
    parser.add_argument("page", type=Path, nargs="?")
    parser.add_argument("--confirm-external", action="store_true")
    args = parser.parse_args(argv)
    if args.mode == "build":
        if args.page is None:
            raise SystemExit("Cần đường dẫn tới trang đã tải về.")
        data = build(args.page.read_text(encoding="utf-8"))
        FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{len(data['questions'])} câu hỏi: {FILE}")
        return 0
    client = Client(RESULTS / "cache", True, CALLS) if args.confirm_external else None
    try:
        found = measure(client)
    except ServiceError as error:
        raise SystemExit(f"Dừng: {error} Chạy lại để tiếp, câu đã nhận được giữ.") from None
    RESULTS.mkdir(parents=True, exist_ok=True)
    output.write_json(RESULTS / "correlation.json", found)
    print(json.dumps(found, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
