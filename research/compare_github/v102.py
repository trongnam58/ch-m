"""v10.2 against the pinned upstream project (1310a41), from the text of the law to a verdict. Offline.

python -m research.compare_github.v102 given-rules    the same rules and logs for both. Runs in full here
python -m research.compare_github.v102 packets DIR    the same inputs for both, for the two modes below
python -m research.compare_github.v102 convert R07 draft.json    one line of our side, from a draft of v10
python -m research.compare_github.v102 score MODE OURS THEIRS    judges two files of rules in one way

given-rules    the rules are known. It measures the checkers
passage        the passage is given. Each side turns it into rules. Needs a model on both sides
full-text      the whole act and a question of business without any article number. Needs a model on both sides

The upstream generator takes a passage it is given and is not kept here, so its full-text mode exists only
with a shared retriever in front of it: that is an integration of ours, and `packets` says so. A side that
was not run has no number.

A file of rules is JSONL, one line for each item: {"item", "clause", "template", "a", "b", "days", "guard"}. "guard" is [field, sign, value]
or null, "condition" the words of a condition that cannot be written so. A line with
"clause": null is a refusal. An item without a line counts as not found. Both stay in every denominator.
"""

import argparse
import json
import re
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random

import numpy as np

from openlaw import layer, questions
from v10 import RESULTS, actions, desk, find, rules, study, trial
from v10.__main__ import _dev, code_digest
from v90 import facts
from v90.base import rights
from v90.base.gate import CONCLUDED, SCORED
from v90.core.cohort import FOLDS, fold
from v90.core.graph import CODES, catalog
from v90.core.sql import sql
from v90.gate import Gate
from v90.logic.assumptions import BINARY, NO, UNK

from . import upstream
from .compare import ALIGNED, aligned

OUT = RESULTS.parent / "v102" / "compare"
UPSTREAM, OURS, SETTLED, FULL, NINE, PLAIN = (
    "kienquang 1310a41",
    "v10.2",
    "v10.2, chính sách đã trả lời như cách hiểu hiện tại",
    "v10.2, chính sách đã trả lời, phần bỏ ngỏ lấy SQL",
    "v9.0",
    "SQL trên log có lỗi",
)
SAME_R12 = "kienquang 1310a41, cùng quy ước R12"
ARMS = (UPSTREAM, SAME_R12, OURS, SETTLED, FULL, NINE, PLAIN)
MODES = ("passage", "full-text")
DECLARE = {"before": "Precedence", "after": "Response"}
FIVE, DRAWS = 5, 2000
COUNTS = (
    "pairs",
    "concluded",
    "wrong",
    "violations",
    "claimed",
    "claimed right",
    "with grounds",
    "grounds right",
)
CLEAN = "clean"  # nothing damaged, one run: it does not depend on a seed
assert ALIGNED  # the reading of R12 the README explains


def _grounds(rows: Sequence[Mapping], code: str) -> dict:
    """verdict of each trigger -> the records it rests on. Only for controls the rule engine of v10 covers."""
    rule = rules.catalogue().get(code)
    return (
        {}
        if rule is None
        else {(i.event, i.verdict): e for i, e in rules.supported(rule, rows)}
    )


def _count(y: str, v: str, right: bool | None = None) -> list[int]:
    done = v in BINARY
    counted = done and right is not None
    return [
        1,
        done,
        done and v != y,
        y == NO,
        v == NO,
        v == NO == y,
        counted,
        bool(counted and right and v == y),
    ]


def _said(
    view: actions.Look, book: Mapping[str, questions.Question]
) -> dict[str, dict]:
    """What each way concludes. As it stands v10.2 holds back what hangs on a question of policy; with every
    question answered as it is read today it says what the log shows under that reading."""
    nine = {
        c: view.levels[c][1] if c in SCORED and view.levels[c][0] == CONCLUDED else UNK
        for c in CODES
    }
    waits = {c for c, n in view.notes.items() if n.status == layer.DEPENDS}
    now = {q: x.now for q, x in book.items()}
    under = {
        c: actions._under(view, c, book, now) for c in waits if nine.get(c, UNK) != UNK
    }
    ten = {c: UNK if c in waits else v for c, v in nine.items()}
    return {OURS: ten, SETTLED: {**nine, **under}, NINE: nine}


def _parts(world: facts.World, gates: Sequence[Gate], case: str, g: int) -> tuple:
    """What judges a loan of fold g: everything learned without fold g, and without that fold only."""
    if len(gates) != FOLDS:
        raise ValueError("Mỗi nhóm hồ sơ cần một bộ gác riêng, không học trên nhóm đó.")
    return world.base.models[case][g], world.known[case][g], gates[g]


def _job(args: tuple) -> tuple[list, Counter]:
    world, gates, damage, seed, g = args
    base, check = world.base, upstream.checker()
    names = [c for c in sorted(base.clean) if fold(c) == g]
    d = desk.Desk(base.policy, *_parts(world, gates, names[0], g), questions.load(), [], {})
    everyone = rights.Access("", rights.AUDITOR, rights.AUDIT, None)
    out, spent = [], Counter()
    for case in names:
        rows = base.clean[case]
        if damage != CLEAN:
            rows = trial.DAMAGE[damage](rows, Random(f"ss/{damage}/{seed}/{case}"))
        if not rows:
            continue
        start = time.perf_counter()
        theirs = check(rows)
        middle = time.perf_counter()
        mine = _said(desk._look(d, rows, everyone), d.book)
        spent += Counter(
            {
                UPSTREAM: middle - start,
                OURS: time.perf_counter() - middle,
                "logs": 1,
                "events": len(rows),
            }
        )
        finished = aligned(rows)
        same = (
            {**theirs, "R12": check(finished)["R12"]}
            if finished and len(finished) < len(rows)
            else theirs
        )
        plain = sql(rows, True)
        full = {
            c: v if v in BINARY else plain.get(c, UNK) for c, v in mine[SETTLED].items()
        }
        said = {UPSTREAM: theirs, SAME_R12: same, FULL: full, PLAIN: plain, **mine}
        for code, y in base.gold[case].items():
            if y not in BINARY:
                spent["no label"] += 1
                continue
            has = _grounds(rows, code)
            right = has == _grounds(base.clean[case], code) if has else None
            counts = [
                _count(
                    y, said[a].get(code, UNK), right if a in (OURS, SETTLED) else None
                )
                for a in ARMS
            ]
            done = mine[SETTLED].get(code, UNK) in BINARY
            out.append((case, code, counts, done))
    return out, spent


def rates(c: Mapping[str, float]) -> dict[str, float | None]:
    def share(a: float, b: float) -> float | None:
        return float(a / b) if b else None

    return {
        "độ phủ": share(c["concluded"], c["pairs"]),
        "sai trong kết luận": share(c["wrong"], c["concluded"]),
        "sai trên mọi lượt": share(c["wrong"], c["pairs"]),
        "precision vi phạm": share(c["claimed right"], c["claimed"]),
        "recall vi phạm": share(c["claimed right"], c["violations"]),
        "F1 vi phạm": share(2 * c["claimed right"], c["claimed"] + c["violations"]),
        "đúng căn cứ trong kết luận có căn cứ": share(
            c["grounds right"], c["with grounds"]
        ),
    }


def _intervals(by_case: np.ndarray) -> dict[str, list[float] | None]:
    """Loans are drawn again, each with all its damaged copies: copies of one loan are no new evidence."""
    n = len(by_case)
    drawn = (
        np.random.default_rng(20261224).multinomial(n, np.full(n, 1 / n), DRAWS)
        @ by_case
    )
    found = [rates(dict(zip(COUNTS, r, strict=True))) for r in drawn]
    out = {}
    for name in found[0]:
        x = [r[name] for r in found if r[name] is not None]
        out[name] = [float(q) for q in np.percentile(x, [2.5, 97.5])] if x else None
    return out


def summary(found: Sequence[tuple]) -> dict:
    names = {c: i for i, c in enumerate(sorted({x[0] for x in found}))}
    table = np.zeros((len(names), len(ARMS), len(COUNTS)))
    for case, _, counts, *_ in found:
        table[names[case]] += counts
    out = {}
    for i, arm in enumerate(ARMS):
        total = dict(zip(COUNTS, map(int, table[:, i].sum(0)), strict=True))
        out[arm] = {
            "đếm": total,
            "tỷ lệ": rates(total),
            "khoảng 95% theo hồ sơ gốc": _intervals(table[:, i]),
        }
    return out


def _by_rule(found: Sequence[tuple]) -> dict:
    out: dict[str, dict] = {}
    for _, code, counts, _ in found:
        for arm, c in zip(ARMS, counts, strict=True):
            old = out.setdefault(code, {}).setdefault(arm, dict.fromkeys(COUNTS, 0))
            out[code][arm] = {
                k: old[k] + int(n) for k, n in zip(COUNTS, c, strict=True)
            }
    return out


def given_rules(seeds: int, workers: int) -> dict:
    before, (world, gates) = code_digest(), _dev()
    jobs = [
        (world, gates, dm, s, g)
        for dm in (CLEAN, *trial.DAMAGE)
        for s in range(1 if dm == CLEAN else seeds)
        for g in range(FOLDS)
    ]
    found: dict[str, list] = {d: [] for d in (CLEAN, *trial.DAMAGE)}
    spent: dict[str, Counter] = {d: Counter() for d in found}
    with ProcessPoolExecutor(workers) as pool:
        for job, (rows, clock) in zip(jobs, pool.map(_job, jobs), strict=True):
            found[job[2]] += rows
            spent[job[2]].update(clock)
    if code_digest() != before:
        raise SystemExit("Mã đã đổi trong lúc đo.")
    out = {}
    for d, rows in found.items():
        c = spent[d]
        clock = {a: 1000 * c[a] / c["logs"] for a in (UPSTREAM, OURS)}
        out[d] = {
            "hồ sơ gốc": len({r[0] for r in rows}), "log": c["logs"], "bản ghi": c["events"],
            "quy tắc": len({r[1] for r in rows}), "lượt không có nhãn đạt hoặc vi phạm": c["no label"],
            "mili giây mỗi log": clock, "cách": summary(rows), "từng quy tắc": _by_rule(rows),
 "trên đúng các lượt v10.2 kết luận khi chính sách đã trả lời": summary([r for r in rows if r[3]]),
        }  # fmt: skip
    return {
        "mode": "given-rules",
        "code": before,
        "upstream": upstream.FILES,
        "seeds": seeds,
        "scopes": out,
        "notes": NOTES,
    }


NOTES = [
    "Nhãn là SQL của dự án trên log sạch. Vì vậy nhãn theo cách hiểu quy tắc của phía ta, có lợi cho phía ta.",
    "`clean` là log công khai như nó vốn có. Ở đó SQL trùng với nhãn vì chính nó là nhãn, nên hàng SQL và hàng lấy SQL cho phần bỏ ngỏ không nói lên điều gì.",
    "`edits` và `outage`: lỗi được cài thêm vào log công khai. Đây không phải lỗi gặp thật.",
    "Quyền: cả hai bên thấy toàn bộ log có lỗi. Chi phí gọi mô hình: 0 ở chế độ này.",
    "R06 không có nhãn tham chiếu nên đứng ngoài mẫu số của mọi cách; các lượt kiểm chỉ gồm 21 quy tắc.",
    "Phía kia trả nhãn và lời giải thích, không trả mã bản ghi, nên cột căn cứ chỉ có ở v10.2. Đúng căn cứ nghĩa là kết luận đúng và dựa trên đúng các bản ghi của log sạch.",
    'Câu trả lời chính sách trong hai cách "đã trả lời" là giả lập: cách hiểu hiện tại, cũng là cách nhãn dùng.',
    "Mỗi hồ sơ được phán bằng mô hình và bộ gác không học từ nhóm của nó.",
    "Dev đã được xem nhiều lần. Các số chỉ mô tả.",
]


# --- the two modes that start from text -----------------------------------------------------


def question(description: str) -> str:
    """The upstream description of a rule without its article: what a business would ask."""
    text = re.sub(
        r"\b(?:under|in|of|per)?\s*\(?Article \d+[a-z]?(?:\(\d+\))*\)?(?:\([a-z]\))?",
        "",
        description,
    )
    return re.sub(r"\s+([:,.;])", r"\1", re.sub(r"\s{2,}", " ", text)).strip()


def packets(folder: Path) -> dict:
    """What each side is given, the same for both. Nothing is sent."""
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} đã có tệp.")
    from v10 import references

    theirs = {r["rule_id"]: r for r in json.loads(upstream._pinned()[upstream.RULES])}
    texts, asked = (
        references.texts(),
        {c: question(theirs[c]["description"]) for c in CODES},
    )
    if left := [c for c, q in asked.items() if "Article" in q]:
        raise ValueError(f"The question still names an article: {left}")
    made = {
        "passage": [{"item": c, "question": asked[c], "clause": catalog()[c].clause, "text": texts[catalog()[c].clause]} for c in CODES],
        "full-text": [{"item": c, "question": asked[c], "clauses": len(texts)} for c in CODES],
        "full-text, shared retriever": [
            {"item": c, "question": asked[c], "retrieved": [{"clause": u, "text": texts[u]} for u in find.rank(asked[c])[:FIVE]]}
            for c in CODES
        ],
    }  # fmt: skip
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in made.items():
        body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        (folder / f"{name.replace(', ', '-').replace(' ', '-')}.jsonl").write_text(
            body, encoding="utf-8", newline="\n"
        )
    found = {c: find.rank(q)[:FIVE] for c, q in asked.items()}
    right = [c for c in CODES if catalog()[c].clause in found[c]]
    return {
        "items": len(CODES),
        "bộ tìm chung thấy đúng khoản trong 5": len(right),
        "thấy": right,
    }


def converted(item: str, draft: Path) -> dict:
    """The first rule of a draft of `python -m v10 study`, in the words both sides are judged by. First is the
    order of the draft: nothing here looks at the answer. A line without a clause says why there is none."""
    if item not in CODES:
        raise ValueError("Mã mục từ R01 đến R22")
    clauses = json.loads(draft.read_text(encoding="utf-8"))["clauses"]
    line = {"item": item, "clause": None}
    made = [(c, x) for c, xs in study.compiled(clauses).items() for x in xs]
    if not made:
        return line | {"why": "bản nháp không có quy tắc nào biên dịch được"}
    clause, rule = made[0]
    if rule.op not in DECLARE or (rule.within and not rule.within[1].startswith("day")):
        return line | {"why": f"không viết được bằng Declare: {rule.op}, {rule.within}"}
    step, trigger = rule.needed[0][0], rule.trigger[0]
    pair = (step, trigger) if rule.op == "before" else (trigger, step)
    days = rule.within[0] if rule.within else None
    return line | {
        "clause": clause, "template": DECLARE[rule.op], "a": pair[0], "b": pair[1], "days": days, "guard": None,
        "condition": rule.condition, "rule": rule.id,
        "others": len(made) - 1,
    }  # fmt: skip


def _same(rule: Mapping, code: str) -> bool:
    """The same rule word for word, its guard included. A rule with a condition of its own is another rule."""
    r = catalog()[code]
    said = rule["template"], rule["a"], rule.get("b"), rule.get("days")
    guard = tuple(rule.get("guard") or ()) or None
    return (
        said == (r.template, r.a, r.b, r.days)
        and guard == r.guard
        and not rule.get("condition")
    )


def judged(path: Path | None) -> dict | None:
    """One side: from the clause it found to the verdicts its rule gives on the clean dev log."""
    if path is None:
        return None
    lines = [
        json.loads(x)
        for x in path.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    by = {x["item"]: x for x in lines}
    if len(by) < len(lines) or by.keys() - set(CODES):
        raise ValueError(f"{path.name}: mỗi mục một dòng, mã từ R01 đến R22")
    got = {c: x for c, x in by.items() if x["clause"] is not None}
    clause = [c for c, x in got.items() if x["clause"] == catalog()[c].clause]
    same = [c for c, x in got.items() if _same(x, c)]
    both = set(clause) & set(same)
    return {
        "mục": len(CODES), "không có dòng": len(CODES) - len(by), "từ chối": len(by) - len(got),
        "có điều kiện riêng": sum(bool(x.get("condition")) for x in got.values()),
        "đúng khoản": len(clause), "đúng quy tắc": len(same), "đúng cả hai": len(both),
        "đúng cả hai trên mọi mục": len(both) / len(CODES), "mục đúng cả hai": sorted(both),
    }  # fmt: skip


def _end_to_end(side: Mapping, arm: str, scope: Mapping[str, Mapping]) -> dict:
    """All checks of all items stay in. Those of an item whose clause or rule was missed count as missed: a
    verdict of another rule is no answer to the question asked."""
    right = set(side["mục đúng cả hai"])
    out: Counter = Counter()
    for code, arms in scope.items():
        c = arms[arm]
        out["lượt kiểm"] += c["pairs"]
        out["vi phạm thật"] += c["violations"]
        if code not in right:
            out["mất vì khoản, quy tắc hoặc từ chối"] += c["pairs"]
            continue
        out["kết luận đúng"] += c["concluded"] - c["wrong"]
        out["kết luận sai"] += c["wrong"]
        out["bỏ ngỏ"] += c["pairs"] - c["concluded"]
        out["vi phạm tìm thấy đúng"] += c["claimed right"]
    return dict(out)


def score(
    mode: str, ours: Path | None, theirs: Path | None, given: Path | None = None
) -> dict:
    """Both sides in one way. With the result of `given-rules` also from the text to the verdicts."""
    mine = judged(ours)
    sides = {OURS: mine, SETTLED: mine, SAME_R12: judged(theirs)}
    out = {
        "mode": mode,
        "sides": sides,
        "not run": [n for n, x in sides.items() if x is None],
    }
    if given:
        scopes = json.loads(given.read_text(encoding="utf-8"))["scopes"]
        out["đầu cuối"] = {
            d: {
                n: None if x is None else _end_to_end(x, n, scope["từng quy tắc"])
                for n, x in sides.items()
            }
            for d, scope in scopes.items()
        }
    return out


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("what", choices=("given-rules", "packets", "convert", "score"))
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--given", type=Path, help="score: the result of given-rules")
    args = ap.parse_args(argv)
    if args.what == "given-rules":
        result = given_rules(args.seeds, args.workers)
    elif args.what == "packets":
        result = packets(Path(args.rest[0]) if args.rest else OUT / "packets")
    elif args.what == "convert":
        if len(args.rest) != 2:
            raise SystemExit("Cần: convert <mã mục> <draft.json>")
        print(
            json.dumps(converted(args.rest[0], Path(args.rest[1])), ensure_ascii=False)
        )
        return 0
    else:
        if len(args.rest) != 3 or args.rest[0] not in MODES:
            raise SystemExit(
                "Cần: score passage|full-text <tệp của ta hoặc -> <tệp của họ hoặc ->"
            )
        files = [None if p == "-" else Path(p) for p in args.rest[1:]]
        result = score(args.rest[0], *files, args.given)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        if args.out.exists():
            raise SystemExit(f"{args.out} đã có. Mỗi lần chạy một tệp mới.")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
