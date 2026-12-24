"""I3: what is left for people on the 125 dev loans, with nothing damaged. Offline, simulated, read-only.

The viewer is a simulated auditor who sees everything. No question of policy has an answer and no paper has
been seen. The clean public log is taken as it is. Three settings are measured and never added up:

as configured            the form on this machine, as it stands
one link for each duty   simulated: every drafted rule is approved, one way of linking for each duty
all links at once        as v10.1 measured it: the ways that exclude each other all count

When it stops is measured for the first setting only: the same person goes on with no limit on cost, once with
nobody answering and once with the simulated replies of HD5. Those come from the same clean log, so nothing new
is found by looking records up again.

Nobody approved these rules. The numbers count requests. They are no saving of time and no threshold.
"""

import dataclasses
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6]))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "hd5"))

import do_chon_viec

from openlaw import questions
from v10 import __main__ as cli
from v10 import actions, cases, chain, choose, desk, session, study
from v10.store import Answers
from v90 import facts
from v90.base import rights

OUT = Path(__file__).with_name(sys.argv[1] if len(sys.argv) > 1 else "ket_qua.json")
VIEWER = rights.Access("kiểm toán giả lập", rights.AUDITOR, rights.AUDIT, None)


def one_link(clauses, proposed):
    """The first way of each duty, in the order of the draft. A stand-in for a choice only a person can make."""
    found = study.candidates(clauses, proposed)
    all_rules = {n for n, x in found.items() if x["type"] == "rule"}
    other = {r.id for made in study.compiled(clauses).values() for rs in study.ways(made).values() for r in rs[1:]}
    no = {n for n, x in found.items() if x["type"] == "reading"}
    return study.checks(clauses, proposed, all_rules - other, no | other)


def measured(d, clean):
    count, kinds, open_ = Counter(), Counter(), []
    for case, rows in clean.items():
        codes = desk.names(d)
        view = desk._look(d, rows, VIEWER)
        first = desk._work(d, view, codes, {}, (), {})
        notes = desk._notes(d, view, codes, first, {}, {})
        mine = choose.duties(d, case, rows, VIEWER, codes=codes, view=view)
        private = {a.request for a in choose.requests(mine) if a.step.kind not in choose.SHARED}
        shared = {a.request for a in choose.requests(mine) if a.step.kind in choose.SHARED}
        open_ += mine
        count["nghĩa vụ còn mở"] += len(mine)
        count["việc riêng, bộ chọn cũ chỉ giữ bước đầu"] += sum(s.kind not in choose.SHARED for s in first)
        count["việc riêng làm được ngay"] += len(private)
        count["ghi chú"] += len(notes)
        count["hồ sơ còn mở"] += bool(mine)
        count["hồ sơ có việc riêng"] += bool(private)
        count["hồ sơ chờ câu chính sách"] += bool(shared)
        count["hồ sơ chỉ có ghi chú"] += bool(notes) and not mine
        count["hồ sơ không còn gì"] += not mine and not notes
    joined = choose.requests(open_)
    kinds.update(a.step.kind for a in joined)
    asked = [a for a in joined if a.step.kind == actions.ASK_POLICY]
    return {
        "đếm": dict(count),
        "loại việc sau khi gộp": dict(sorted(kinds.items())),
        "câu chính sách khác nhau": len(asked),
        "hồ sơ mà mỗi câu phục vụ": sorted((len({u.case for u in a.serves}) for a in asked), reverse=True),
    }


def stopped(d, world, ask):
    """All loans as one batch, no limit on cost: why it stopped and what is still open."""
    kinds = Counter()

    def asked(a):
        kinds[a.step.kind] += 1
        return ask(a)

    with tempfile.TemporaryDirectory() as home:
        answers = Answers(Path(home) / "answers.json", questions.load(), "dev")
        s = session.Setting(lambda: d, answers, VIEWER.person, VIEWER.purpose, asked, 10**6)
        r = session.run(s, world.base.clean, sorted(world.base.clean))
    return {
        "lý do dừng": r.stop,
        "yêu cầu riêng": sum(n for k, n in kinds.items() if k not in choose.SHARED),
        "yêu cầu dùng chung": sum(n for k, n in kinds.items() if k in choose.SHARED),
        "theo loại": dict(sorted(kinds.items())),
        "nghĩa vụ còn mở": len(r.open),
        "hồ sơ còn mở": len({u.unit.case for u in r.open}),
    }


def main():
    if OUT.exists():
        raise SystemExit(f"{OUT} đã có.")
    before = cli.code_digest()
    world, gate = facts.dev(), cases.release()
    state = cli._draft()
    clauses = state["clauses"]
    proposed = cli._proposed(state, clauses)
    active, exceptions = cli._confirmed()
    settings = {
        "như cấu hình trên máy": (active, exceptions),
        "giả lập, một cách nối cho mỗi nghĩa vụ": (one_link(clauses, proposed), {}),
        "giả lập, mọi cách nối cùng lúc như v10.1": (chain._checks(clauses, proposed, chain.REFUSED), {}),
    }
    ways = [rs for made in study.compiled(clauses).values() for rs in study.ways(made).values()]
    out = {
        "mã": before,
        "hồ sơ": len(world.base.clean),
        "nghĩa vụ có nhiều cách nối loại trừ nhau": len(ways),
        "số cách nối của chúng": sum(map(len, ways)),
        "cấu hình": {},
    }
    for name, (checks, limits) in settings.items():
        d = desk.desk(world, world.base.policy, gate, questions.load(), checks, limits)
        rules_ = {c.rule.id for c in checks}
        out["cấu hình"][name] = {
            "quy tắc được dùng": len(rules_),
            "nghĩa vụ của luật": len({r.rsplit(".", 1)[0] for r in rules_}),
            "kiểm tra": len(desk.names(d)),
        } | measured(d, world.base.clean)
        if checks is active:
            who = dataclasses.replace(world.base.policy, auditors=world.base.policy.auditors | {VIEWER.person})
            d = desk.desk(world, rights.approve(who), gate, questions.load(), checks, limits)  # simulated
            source = do_chon_viec.Source(world, questions.load())
            out["khi dừng, như cấu hình trên máy"] = {
                "không ai trả lời": stopped(d, world, session.nobody),
                "phản hồi giả lập như HD5": stopped(d, world, source),
            }
    if cli.code_digest() != before:
        raise SystemExit("Mã đã đổi trong lúc đo.")
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
