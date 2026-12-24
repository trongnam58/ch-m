"""The six questions of policy, answered as the rules and the checker of kienquang (1310a41) answer them.

First their checker is asked, on one tiny made-up loan for each question. Then v10.2 gets those answers, simulated,
and both sides are scored on dev against labels made under those answers. The answers stay in this process: no
approval of the product is written. Their author never stated these answers, they are read off the code.
"""

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT))

from openlaw import questions
from research.compare_github import upstream, v102
from v10 import actions, trial
from v10.__main__ import _dev, code_digest
from v90.core.graph import ACT, LIFE, TIME
from v90.core.sql import sql
from v90.logic.assumptions import NO, UNK, YES

THEIRS = {"Q1": "không", "Q2": "có", "Q3": "có", "Q4": "có", "Q5": "không", "Q6": "không"}
SHOWN = (v102.UPSTREAM, v102.OURS, v102.SETTLED)
ONLINE, MAIL, CALL = "O_Sent (online only)", "O_Sent (mail and online)", "W_Call after offers"
# question -> (check, records as (activity, day, other fields), what the checker says when the answer is THEIRS)
PROBES = [
    ("Q1", "R05", [("O_Created", 0, {}), (ONLINE, 1, {})], NO),
    ("Q1", "R07", [(ONLINE, 1, {}), ("O_Accepted", 2, {})], NO),
    ("Q1", "R09", [("O_Create Offer", 0, {}), (ONLINE, 1, {})], NO),
    ("Q1", "R15", [(ONLINE, 1, {}), ("A_Cancelled", 2, {})], NO),
    ("Q1", "R16", [(ONLINE, 1, {}), ("O_Cancelled", 2, {})], NO),
    ("Q2", "R12", [(CALL, 1, {LIFE: "ate_abort"}), ("A_Validating", 2, {})], YES),
    ("Q3", "R15", [(MAIL, 1, {}), ("A_Cancelled", 21, {})], NO),
    ("Q4", "R16", [(MAIL, 1, {}), ("O_Cancelled", 41, {})], NO),
    ("Q5", "R17", [("O_Create Offer", 1, {"CreditScore": 0, "case:ApplicationType": "Limit raise"}), ("A_Pending", 2, {})], NO),
    ("Q6", "R20", [("A_Create Application", 1, {"case:RequestedAmount": 0})], NO),
]  # fmt: skip


def probe(fields, check):
    out = []
    for q, code, events, expected in PROBES:
        rows = []
        for act, day, more in events:
            base = dict.fromkeys(fields) | {"case:concept:name": "x", LIFE: "complete", "CreditScore": 700}
            base |= {"case:RequestedAmount": 5000, "case:ApplicationType": "New credit"}
            rows.append(base | {ACT: act, TIME: datetime(2016, 1, 1, tzinfo=UTC) + timedelta(days=day)} | more)
        said = check(rows)[code]
        assert said == expected, (q, code, said)
        out.append([q, code, said])
    return out


def _said(view, book):
    """v102._said with their answers in place of the ones v9.0 assumes."""
    said = _plain(view, book)
    waits = {c for c, n in view.notes.items() if n.status == v102.layer.DEPENDS}
    under = {c: actions._under(view, c, book, THEIRS) for c in waits if said[v102.NINE].get(c, UNK) != UNK}
    return {**said, v102.SETTLED: {**said[v102.NINE], **under}}


_plain, v102._said = v102._said, _said  # at import, so the worker processes have it too


def _job(args):
    return v102._job(args)


def labels(world):
    book = questions.load()
    other = tuple(q for q, a in THEIRS.items() if a != book[q].now)
    changed = {c for q in other for c in book[q].rules}
    out = {}
    for case, rows in world.base.clean.items():
        now = sql(list(questions.read_as(book, rows, other)), True)
        out[case] = {c: now[c] if c in changed else y for c, y in world.base.gold[case].items()}
    return out


def main():
    target = Path(__file__).with_name(sys.argv[1] if len(sys.argv) > 1 else "ket_qua.json")
    if target.exists():
        raise SystemExit(f"{target} đã có.")
    before, (world, gates), check = code_digest(), _dev(), upstream.checker()
    fields = next(iter(world.base.clean.values()))[0].keys()
    probed, old, new = probe(fields, check), world.base.gold, labels(world)
    theirs = {n: check(rows) for n, rows in world.base.clean.items()}
    changed = Counter((c, y, new[n][c]) for n in old for c, y in old[n].items() if y != new[n][c])
    clash = Counter((c, y, theirs[n][c]) for n in new for c, y in new[n].items() if y in v102.BINARY and y != theirs[n][c])
    world = world._replace(base=_with(world.base, new)) if hasattr(world, "_replace") else replace(world, base=_with(world.base, new))
    jobs = [
        (world, gates, d, s, g)
        for d in (v102.CLEAN, *trial.DAMAGE) for s in range(1 if d == v102.CLEAN else 3) for g in range(5)
    ]  # fmt: skip
    found = {d: [] for d in (v102.CLEAN, *trial.DAMAGE)}
    with ProcessPoolExecutor(4) as pool:
        for job, (rows, _) in zip(jobs, pool.map(_job, jobs), strict=True):
            found[job[2]] += rows
    assert code_digest() == before
    body = {
        "mã": before, "đáp án đọc từ mã của họ": THEIRS, "hỏi thử bộ kiểm của họ": probed,
        "nhãn đổi so với cách hiểu của v9.0": [[*k, n] for k, n in changed.items()],
        "vi phạm trong nhãn": [sum(y == NO for x in g.values() for y in x.values()) for g in (old, new)],
        "nhãn mới khác bộ kiểm của họ trên log sạch": [[*k, n] for k, n in clash.items()],
        "cách": {d: {a: r for a, r in v102.summary(rows).items() if a in SHOWN} for d, rows in found.items()},
    }  # fmt: skip
    target.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _with(base, gold):
    return base._replace(gold=gold) if hasattr(base, "_replace") else replace(base, gold=gold)


if __name__ == "__main__":
    main()
