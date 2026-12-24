"""The six parts in one line: from an official question to what a person does next on a dev case.

Offline. It reuses the draft on disk, so it says what that draft is worth, not what a new one would be.
Nobody has approved anything: the decisions below are simulated, always all alike, to see whether
an approval reaches the case. The numbers count where work stops and what is asked for. They say
nothing about whether a rule reads the law correctly.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import Executor

from openlaw import questions
from v90 import facts, gate
from v90.base import rights
from v90.base.report import table
from v90.core.cohort import fold
from v90.core.sql import sql
from v90.logic.assumptions import YES

from . import VERSION, actions, assume, correlation, desk, find, lawcheck, rules, study

TOP, ROUNDS = 5, 6
NONE, BLANK, REFUSED, OPEN = SCENARIOS = ("none", "readings blank", "readings refused", "readings open")
SAY = {
    NONE: "Chưa duyệt gì: v9.0 và sáu câu hỏi viết tay",
    BLANK: "Duyệt các quy tắc, chưa quyết định cách hiểu nào",
    REFUSED: "Duyệt các quy tắc, bác mọi cách hiểu khác",
    OPEN: "Duyệt các quy tắc và các cách hiểu khác, để người phụ trách chính sách chọn",
}
ONLINE = "Q1"  # the handwritten question on sending online only
# Two simulated policy owners. One takes whatever lets a case pass, the other never does.
WIDE, STRICT = OWNERS = ("rộng", "chặt")


def _says(owner: str, question: str, checks: Sequence[lawcheck.Check]) -> str:
    axis = next((c.readings[question].axis for c in checks if question in c.readings), None)
    # Leaving a channel out is the one reading that makes a rule stricter.
    return "có" if (owner == WIDE) == (axis != assume.CHANNEL) else "không"


def funnel(clauses: Mapping[str, Mapping]) -> dict[str, int]:
    """How many official questions get past each part, starting without knowing the clause."""
    made = study.compiled(clauses)
    joined = {c for c, found in made.items() if any(study.matches(r, c) for r in found)}
    out: Counter = Counter()
    for q in correlation.load().values():
        if not (answer := set(q["answer"])):
            continue
        right = set(find.rank(q["heading"])[:TOP]) & answer
        stages = {
            "questions": True,
            "right provision found": bool(right),
            "and drafted": bool(right & clauses.keys()),
            "and compiled to a rule": any(made.get(c) for c in right),
            "and checked by v9.0 too": bool(right & joined),
        }
        out.update(name for name, past in stages.items() if past)
    return dict(out)


def _follow(d: desk.Desk, rows: list, access: rights.Access, code: str, owner: str) -> tuple[str, ...]:
    """The steps one person takes on one check until nothing in the log is left to do."""
    answers, held, path = {}, [], []
    for _ in range(ROUNDS):
        found = desk.work(d, rows, access, [code], answers, held)
        if not found:
            return (*path, "DONE")
        if found[0].kind == actions.DECIDE:
            return (*path, "DONE, FORM OPEN")
        path.append(found[0].kind + " + FORM OPEN" * (found[-1].kind == actions.DECIDE))
        if found[0].kind == actions.ASK_POLICY:
            answers |= {
                s.what[0]: _says(owner, s.what[0], d.checks) for s in found if s.kind == actions.ASK_POLICY
            }
        elif found[0].kind == actions.PROOF:
            held += [
                code,
                *(c.rule.id for c in d.checks if c.name == code and c.document == found[0].what[0]),
            ]
        elif found[0].kind == actions.FIND_RECORD and found[0].what[0] not in held:
            held.append(found[0].what[0])  # looked for; the clean log has nothing more
        else:
            return tuple(path)
    raise RuntimeError(f"{code}: the steps do not end: {path}")


def _checks(clauses: Mapping[str, Mapping], proposed: Mapping, scenario: str) -> list[lawcheck.Check]:
    found = study.candidates(clauses, proposed)
    approved = {n for n, x in found.items() if x["type"] == "rule"} if scenario != NONE else set()
    # Left open, a simulated person still refuses to leave out a channel v9.0 has always counted.
    counted = {a for r in rules.catalogue().values() for g in r.needed for a in g}
    readings = {n: x for n, x in found.items() if x["type"] == "reading"}
    if scenario == BLANK:
        return study.checks(clauses, proposed, approved, set(), exclusive=False)
    refused = {n for n, x in readings.items() if scenario == REFUSED or x["choice"] in counted}
    # Every rule at once, as measured in v10.1. On a real form only one way to link a duty may stand.
    return study.checks(clauses, proposed, approved | (readings.keys() - refused), refused, exclusive=False)


def _desk(world: facts.World, gates: Sequence[gate.Gate], case: str, checks: list) -> desk.Desk:
    base, g = world.base, fold(case) if len(gates) > 1 else 0
    parts = base.models[case][g], world.known[case][g], gates[g]
    return desk.Desk(base.policy, *parts, questions.load(), checks, {})


def follow(job: tuple) -> dict:
    """(check, answer of the policy owner) -> case -> path. The viewer may see everything."""
    world, gates, checks = job
    codes = dict.fromkeys(["R07", *(c.name for c in checks)])
    viewer, out = rights.Access("", rights.AUDITOR, rights.HANDLE, None), {}
    for case, rows in world.base.clean.items():
        d = _desk(world, gates, case, checks)
        for code in codes:
            for owner in OWNERS:
                out.setdefault((code, owner), {})[case] = _follow(d, rows, viewer, code, owner)
    return out


def _documents(world: facts.World, paths: Mapping) -> dict[str, list[int]]:
    """R07 only, judged by the SQL of v9.0 and not by the code under test: of the cases whose order is
    right for this owner, how many were asked for the document."""
    book, out = questions.load(), {}
    for owner, other in ((WIDE, (ONLINE,)), (STRICT, ())):
        right = [
            c
            for c, rows in world.base.clean.items()
            if sql(questions.read_as(book, rows, other), True)["R07"] == YES
        ]
        asked = sum(actions.PROOF in paths["R07", owner][c] for c in right)
        out["Chỉ gửi online " + ("được tính" if other else "không được tính")] = [asked, len(right)]
    return out


def _replaced(by_hand: Mapping, by_law: Mapping) -> list[int]:
    """Runs where the drafted rule and v9.0 with its handwritten question end alike on R07."""
    same = [
        (actions.CONFIRM in by_hand["R07", owner][c]) == (actions.CONFIRM in path)
        for owner in OWNERS
        for c, path in by_law["R07", owner].items()
    ]
    return [sum(same), len(same)]


def measure(
    world: facts.World,
    gates: Sequence[gate.Gate],
    clauses: Mapping[str, Mapping],
    proposed: Mapping,
    pool: Executor,
) -> dict:
    out = {"funnel": funnel(clauses), "cases": len(world.base.clean), "scenarios": {}}
    made = {s: _checks(clauses, proposed, s) for s in SCENARIOS}
    done = pool.map(follow, [(world, gates, checks) for checks in made.values()])
    paths = dict(zip(SCENARIOS, done, strict=True))
    for scenario, checks in made.items():
        out["scenarios"][scenario] = {
            "own checks": sum(c.control is None for c in checks),
            "documents": len({c.document for c in checks if c.document}),
            "paths": {
                f"{code} {owner}": dict(Counter(" > ".join(p) for p in by_case.values()))
                for (code, owner), by_case in paths[scenario].items()
            },
        }
    if any(c.control == "R07" for c in made[OPEN]):
        out["documents asked, R07"] = _documents(world, paths[OPEN])
        out["same end as the handwritten question"] = _replaced(paths[NONE], paths[OPEN])
    return out


STAGES = {
    "questions": "Câu hỏi có đáp án chính thức",
    "right provision found": f"Tìm được điều khoản đúng trong {TOP} kết quả đầu, không cho biết số điều",
    "and drafted": "Điều khoản đó đã có bản nháp",
    "and compiled to a rule": "Bản nháp thành quy tắc chạy được",
    "and checked by v9.0 too": "Quy tắc khớp một kiểm tra có sẵn",
}


def markdown(result: Mapping) -> str:
    lines = [
        f"# v{VERSION} xuyên suốt sáu phần · dev",
        (
            "Dùng lại bản nháp trên máy, không gọi mô hình. Mọi quyết định duyệt ở đây là **giả lập**. "
            "Phép đo cho biết tri thức đã duyệt có tới được hồ sơ không, không cho biết quy tắc đúng luật."
        ),
        "## Từ câu hỏi đến quy tắc\n\n"
        + table(("Qua được bước", "Số câu"), [(STAGES[k], str(result["funnel"].get(k, 0))) for k in STAGES]),
    ]
    for scenario, x in result["scenarios"].items():
        rows = [
            (*name.rsplit(" ", 1), path, str(n))
            for name, paths in x["paths"].items()
            for path, n in sorted(paths.items(), key=lambda p: -p[1])
        ]
        lines.append(
            f"## {SAY[scenario]}\n\nKiểm tra mới ngoài v9.0: {x['own checks']}. "
            f"Loại chứng từ biết để xin: {x['documents']}.\n\n"
            + table(("Kiểm tra", "Người phụ trách chính sách nói", "Các bước", "Hồ sơ"), rows)
        )
    if "documents asked, R07" in result:
        asked = [(k, f"{a}/{n}") for k, (a, n) in result["documents asked, R07"].items()]
        same, n = result["same end as the handwritten question"]
        lines.append(
            "## R07 đối chiếu bằng SQL của v9.0\n\n"
            + table(("Cách hiểu", "Đúng thứ tự và được yêu cầu chứng từ"), asked)
            + f"\n\nKết cục giống câu hỏi viết tay Q1: {same}/{n} lượt."
        )
    return "\n\n".join(lines) + "\n"
