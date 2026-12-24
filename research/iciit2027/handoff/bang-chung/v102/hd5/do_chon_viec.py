"""HD5: does the choice of the next request settle more duties for the same cost? Offline, on dev, simulated.

Every way starts from the same damaged logs, with the same rights, controls, costs, budget and replies.
Nothing the chooser reads comes from the clean log. The replies do: a record comes back as the clean log
has it, a question of policy is answered with the reading v9.0 already uses, and a paper on a breach shows
the verdict of the clean log. So CONFIRM is right by construction, and "right" below means equal to the
plain SQL on the clean log, a technical target and not a finding of law. Costs are assumed units.

Every loan is judged by a model and a gate that did not learn from its fold.

A loan that is sent on goes to a simulated auditor who sees everything and works on what is left of the
budget, in the same way, from the records as they are by then. No person took part.

The budget of a group of 25 loans is one purse for the person who sees all. For the person with limited rights
each loan has its own. An interval resamples the 125 loans: the seeds damage the same loans, so they are
summed for each loan first and are not taken for more loans. It does not cover that loans of a group share a
purse.

What is switched off:
no joining   one request for each check, though several rest on the same paper
no sharing   every loan pays for its own question of policy. Limited view: an answer is not kept for the next
             loan. View of all: the chooser is charged for each loan that waits, all at once. It cannot buy the
             answer for some of them only, so sharing looks better there than it is when the budget is short
no ranking   the same requests in an order drawn from their digest, which knows neither duties nor cost
"""

import argparse
import dataclasses
import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))

import numpy as np

from openlaw import questions
from research.compare_github.v102 import _parts
from v10 import RESULTS, actions, choose, desk, session, trial
from v10.__main__ import _dev, code_digest
from v10.session import Reply, Setting
from v10.session import key as digest
from v10.store import Answers
from v90 import repair
from v90.base import facts as facts89
from v90.base import rights
from v90.core.cohort import fold
from v90.core.graph import ACT
from v90.logic.assumptions import NO, UNK, YES

HERE = Path(__file__).parent
WHO = "kiểm toán giả lập"
SEEDS = 3
FIRST, FREE = "việc đầu tiên", "không giới hạn"
BUDGETS = {"2 mỗi hồ sơ": 2, "4 mỗi hồ sơ": 4, "8 mỗi hồ sơ": 8, FREE: 10**6}
COSTS = {
    "đơn vị": {},
    "mở tài liệu đắt": {"open": dict.fromkeys(("PROOF", "CONFIRM"), 5)},
    "kiểm nội dung đắt": {"content": 5},
    "chuyển và hỏi đắt": {"open": {"ASK_POLICY": 5}, "transfer": 5},
}


def _front(open_):
    """Only the first step of each check, as desk.ask keeps it."""
    out = []
    for u in open_:
        later = {c for n in u.needs[1:] for c in n if c.kind not in choose.SHARED}
        out.append(u._replace(barred={**dict.fromkeys(later - set(u.needs[0]), "chưa tới lượt"), **u.barred}))
    return out


def _by_loan(found):
    return sorted(found, key=lambda a: min(u.case for u in a.serves))


def fixed(open_, costs):
    """Loan by loan, check by check, the first step, nothing joined."""
    found = choose.requests(_front(open_), costs, merge=False, share=False)
    return sorted(found, key=lambda a: (min(a.serves), a.request))


def present(open_, costs):
    """The order of `next`: loan by loan, what serves most checks first."""
    return _by_loan(choose.most_duties(choose.requests(_front(open_), costs)))


def most(open_, costs):
    return choose.most_duties(choose.requests(open_, costs))


def no_joining(open_, costs):
    return choose.ranked(choose.requests(open_, costs, merge=False))


def no_sharing(open_, costs):
    """Every loan pays for its own question of policy: one price for each loan that waits. See the top."""
    found = choose.requests(open_, costs)
    return choose.ranked(
        a._replace(cost=a.cost * len({u.case for u in a.serves})) if a.step.kind in choose.SHARED else a
        for a in found
    )


def no_ranking(open_, costs):
    return sorted(choose.requests(open_, costs), key=lambda a: digest(a.request))


WAYS = {
    "mẫu cố định": fixed,
    "bộ chọn hiện tại": present,
    "nhiều nghĩa vụ nhất": most,
    "có chi phí": choose.best,
    "có chi phí, không gộp": no_joining,
    "có chi phí, không dùng chung chính sách": no_sharing,
    "có chi phí, không xếp hạng": no_ranking,
}


class Source:
    """Where replies come from. The chooser never sees it."""

    def __init__(self, world, book):
        self.clean, self.gold, self.book = world.base.clean, world.base.gold, book
        self.count = Counter()
        self.touched = set()  # the checks some request was made for

    def __call__(self, a):
        kind, what = a.step.kind, a.step.what[0]
        self.touched |= {(u.case, u.code) for u in a.serves}
        self.count["hỏi chung" if kind in choose.SHARED else "hỏi riêng"] += 1
        if kind == actions.ASK_POLICY:
            return Reply(answer=self.book[what].now, by=WHO)
        case = a.serves[0].case
        if kind == actions.ROUTE:
            self.count["chuyển"] += 1
            return Reply(session.SILENT)
        if kind == actions.CONFIRM:
            return Reply(proven={c: NO if self.gold[case].get(c.what) == NO else YES for c in a.contents})
        if kind in actions.RECORDS:
            asked = {c.offer for c in a.contents}
            rows = [r for r in self.clean[case] if r[ACT] == what]
            return Reply(rows=[r for r in rows if "" in asked or repair.offer(r) in asked])
        return Reply(session.SILENT)


def _logs(world, damage, seed, names):
    out = {}
    for case in names:
        rows = trial.DAMAGE[damage](world.base.clean[case], Random(f"v102/{damage}/{seed}/{case}"))
        if rows:
            out[case] = rows
    return out


def _run(world, d, source, logs, viewer, pick, costs, budget, limit, folder):
    """{(case, check): verdict} at the end, what was spent, and what was open at the start."""
    policy, codes = d.policy, list(world.base.gold[next(iter(logs))])
    book = questions.load()
    spent, before, after = 0.0, {}, {}
    # One person for each loan in the limited view, so each loan is a batch of its own there.
    batches = [(WHO, rights.AUDIT, list(logs))]
    if viewer == "limited":
        batches = []
        for case, rows in logs.items():
            if people := facts89.team(rows, policy):
                who = Random(f"v102/viewer/{case}").choice(people)
                batches.append((who, rights.HANDLE, [case]))
    for n, (who, purpose, names) in enumerate(batches):
        # What policy said stays, for whoever asks next, unless sharing is switched off.
        answers = Answers(folder / (f"answers{n}.json" if pick is no_sharing else "answers.json"), book, "dev")
        s = Setting(lambda: d, answers, who, purpose, source, budget * len(names), costs, pick, codes, limit)
        start = session.run(s._replace(budget=0), logs, names)
        before |= session.verdicts(s, start)
        r = session.run(s, logs, names)
        spent += r.spent
        after |= session.verdicts(s, r)
        # A loan that was sent on takes every check with it that waits for that role, joined or not.
        moved = {
            (u.unit.case, u.unit.code)
            for u in r.open
            if any(c.kind == actions.ROUTE and why == choose.WAITING for c, why in u.barred.items())
        }
        if moved and limit is None:
            left = budget * len(names) - r.spent
            now = {c: r.loans[c].rows for c in names}
            for case in sorted({c for c, _ in moved}):
                mine = sorted(k for c, k in moved if c == case)
                t = Setting(lambda: d, answers, WHO, rights.AUDIT, source, left, costs, pick, mine)
                q = session.run(t, now, [case])
                left, spent = left - q.spent, spent + q.spent
                after |= session.verdicts(t, q)
    return before, after, spent


def by_loan(gold, before, after):
    """{loan: (settled right, open at the start)}"""
    out = {}
    for (case, code), first in before.items():
        y = gold[case].get(code, UNK)
        if y != UNK and first == UNK:
            right, all_ = out.get(case, (0, 0))
            out[case] = right + (after[case, code] == y), all_ + 1
    return out


def tally(gold, before, after, spent, count, touched):
    """Counts of one run. A check nobody could judge has no label and is counted apart. A verdict nothing was
    asked for is a new verdict on a check that no request was made for: a record that came back for another
    check may support it, so it is the most that can be without grounds, and not a count of such verdicts."""
    c = Counter({"chi phí": spent, "hồ sơ": len({k[0] for k in before}), **count})
    for (case, code), first in before.items():
        last, y = after[case, code], gold[case].get(code, UNK)
        c["lượt kiểm"] += 1
        c["kết luận mới"] += first == UNK and last != UNK
        c["kết luận mới không có yêu cầu nào cho nó"] += first == UNK and last != UNK and (case, code) not in touched
        if y == UNK:
            c["không có đáp án"] += 1
            continue
        c["mở lúc đầu"] += first == UNK
        c["giải quyết đúng"] += first == UNK and last == y
        c["giải quyết sai"] += first == UNK and last not in (y, UNK)
        c["còn mở"] += last == UNK
        c["kết luận"] += last != UNK
        c["kết luận sai"] += last not in (y, UNK)
        c["báo sai"] += last == NO and y != NO
        c["bỏ sót"] += last not in (NO, UNK) and y == NO
        c["vi phạm thật"] += y == NO
    c["hồ sơ còn mở"] += len({k[0] for k, v in after.items() if v == UNK})
    return c


def remembered(look):
    """The same view of the same records is worked out once for all ways. It changes no result."""
    kept = {}

    def found(d, rows, access):
        name = id(d), tuple(map(id, rows)), access
        if name not in kept:
            kept[name] = d, list(rows), look(d, rows, access)  # held, so that no id is used again
        return kept[name][2]

    return found


def remembered_steps(found_):
    """The steps of one check on one view, under the same answers and searches. Views are kept above."""
    kept = {}

    def found(d, view, code, answers, held):
        name = id(d), id(view), code, tuple(sorted(answers.items())), tuple(sorted(held))
        if name not in kept:
            kept[name] = found_(d, view, code, answers, held)
        return kept[name]

    return found


def job(args):
    world, gates, damage, seed, g, viewer, cost_name, ways, budgets = args
    base = world.base
    auditors = base.policy.auditors | {WHO}
    policy = rights.approve(dataclasses.replace(base.policy, auditors=auditors))
    names = [c for c in sorted(base.clean) if fold(c) == g]
    logs = _logs(world, damage, seed, names)
    d = desk.Desk(policy, *_parts(world, gates, names[0], g), questions.load(), [], {})
    plain = desk._look, desk._found
    desk._look, desk._found = remembered(desk._look), remembered_steps(desk._found)
    out = {}
    for way in ways:
        for label, budget in budgets.items():
            source = Source(world, questions.load())
            limit = 1 if label == FIRST else None
            with tempfile.TemporaryDirectory() as home:
                done = _run(
                    world, d, source, logs, viewer, WAYS[way], choose.costs(COSTS[cost_name]), budget, limit, Path(home)
                )
            counted = tally(base.gold, *done, source.count, source.touched)
            out[damage, viewer, cost_name, label, way, seed, g] = counted, by_loan(base.gold, *done[:2])
    desk._look, desk._found = plain
    return out


def share(a, b):
    return None if not b else a / b


def rates(c):
    return {
        "giải quyết đúng / mở lúc đầu": share(c["giải quyết đúng"], c["mở lúc đầu"]),
        "chi phí / nghĩa vụ đúng": share(c["chi phí"], c["giải quyết đúng"]),
        "kết luận sai / kết luận": share(c["kết luận sai"], c["kết luận"]),
        "bỏ sót / vi phạm thật": share(c["bỏ sót"], c["vi phạm thật"]),
    }


def difference(loans, key_, a, b, draws=2000):
    """Way a less way b, settled right over open at the start, resampling the loans in pairs. A loan with
    nothing open adds nothing to either side."""
    names = sorted({k[5] for k in loans if k[:4] == key_})
    pairs = [(loans.get((*key_, a, n), (0, 0)), loans.get((*key_, b, n), (0, 0))) for n in names]
    table = np.array([[x[0] - y[0], x[1]] for x, y in pairs], float)
    rng = np.random.default_rng(20261224)
    drawn = table[rng.integers(0, len(table), (draws, len(table)))].sum(1)
    found = drawn[:, 0] / np.maximum(drawn[:, 1], 1)
    return [float(table[:, 0].sum() / max(table[:, 1].sum(), 1)), *map(float, np.percentile(found, [2.5, 97.5]))]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=HERE / "ket_qua.json")
    ap.add_argument("--seeds", type=int, default=SEEDS)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"{args.out} đã có. Lưu lần chạy mới vào tệp khác.")
    before = code_digest()
    world, gates = _dev()
    budgets = {FIRST: 10**6, **BUDGETS}
    jobs = [
        (world, gates, damage, seed, g, viewer, "đơn vị", list(WAYS), budgets)
        for damage in trial.DAMAGE for seed in range(args.seeds) for g in range(5) for viewer in trial.VIEWERS
    ]  # fmt: skip
    # Sensitivity to the assumed costs: one budget, the four main ways, the person who sees all.
    main_ways = list(WAYS)[:4]
    jobs += [
        (world, gates, damage, seed, g, "whole", name, main_ways, {"8 mỗi hồ sơ": 8})
        for name in list(COSTS)[1:] for damage in trial.DAMAGE for seed in range(args.seeds) for g in range(5)
    ]  # fmt: skip
    parts = {}
    with ProcessPoolExecutor(args.workers) as pool:
        for found in pool.map(job, jobs):
            parts |= found
    total, loans = {}, {}
    for k, (c, each) in parts.items():
        total.setdefault(k[:5], Counter()).update(c)
        for case, (right, open_) in each.items():
            old = loans.get((*k[:5], case), (0, 0))
            loans[*k[:5], case] = old[0] + right, old[1] + open_
    compared = []
    for k in dict.fromkeys(k[:4] for k in total):
        for other in (w for w in WAYS if w != "có chi phí" and (*k, w) in total):
            compared.append([*k, "có chi phí trừ " + other, *difference(loans, k, "có chi phí", other)])
    if code_digest() != before:
        raise SystemExit("Mã đã đổi trong lúc đo.")
    rows = [[*k, dict(c), rates(c)] for k, c in total.items()]
    body = {
        "code": before, "loans": len(world.base.clean), "seeds": args.seeds, "budgets": budgets, "costs": COSTS,
        "results root": RESULTS.name, "rows": rows, "differences": compared,
    }  # fmt: skip
    args.out.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(args.out)


if __name__ == "__main__":
    main()
