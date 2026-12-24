"""What a result rests on. Four answers that no single number replaces:

applies    does the duty arise on this loan, and does an exception take it out of the clause
order      what the rule says of the records
blocked    everything still in the way, by kind
score      how sure v9.0 is, where that was measured. It informs and never decides: a missing record, a
           reading nobody settled or a right somebody lacks is not made up for by a high number

A result is concluded only when the duty applies, the order is told and nothing is in the way. The record
is made from the person's own view, so it holds nothing their screen may not show.

Every record names the rule that decided and its version. Where the rule engine of v10 reads the rule and
agrees with the answer, the records that settle each event are listed. Elsewhere the records the check
reads are listed and the line says that this is not the same thing.
"""

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from openlaw import layer
from v90 import repair
from v90.base import rights
from v90.base.explain import SHORT
from v90.base.gate import CONCLUDED
from v90.core.graph import ACT, catalog, identifier, key
from v90.logic.assumptions import NO as WRONG
from v90.logic.assumptions import OFF, UNK
from v90.logic.assumptions import YES as RIGHT

from . import actions, desk, fields, intake, lawcheck, rules, scope

YES, NO, OPEN, NOTHING = ("có áp dụng", "nằm ngoài khoản", "chưa rõ có áp dụng", "chưa phát sinh")
READING, RIGHTS, EXCEPTION, MISSING, LINK, TIMES, RECORD, PAPER, CONTENT, RUNNING = (
    "chờ chốt cách hiểu",
    "ngoài quyền người hỏi",
    "chờ xét ngoại lệ",
    "thiếu bản ghi",
    "bản ghi chưa rõ thuộc offer nào",
    "thời điểm thiếu hoặc mâu thuẫn",
    "bản ghi thiếu dữ liệu hoặc mâu thuẫn",
    "chờ đối chiếu chứng từ",
    "nhật ký không cho thấy nội dung",
    "chưa hết thời hạn",
)
NOT_CHECKED = "v10 không kết luận kiểm tra này vì chưa có đáp án tham chiếu"
WHY = {
    actions.ASK_POLICY: READING,
    actions.DECIDE: READING,
    actions.ROUTE: RIGHTS,
    actions.SCOPE: EXCEPTION,
    actions.FIND_RECORD: MISSING,
    actions.CHECK_LINK: LINK,
    actions.CHECK_TIME: TIMES,
    actions.CHECK_RECORD: RECORD,
    actions.CONFIRM: PAPER,
    actions.PROOF: CONTENT,
}
MEASURED = "v9.0 đã cân khả năng mất bản ghi, với tỷ lệ sai đo được"
SEARCHED = "đã tra nguồn mọi bản ghi còn thiếu của kiểm tra này"
ANSWERED = "theo câu trả lời chính sách đã chốt, khác cách hiểu mà v9.0 đã đo"
NO_BASIS = "chưa có căn cứ rằng nhật ký đầy đủ, nên thiếu bản ghi chưa phải vi phạm"
SCORE = "điểm này không bù cho phần còn vướng"
ESTIMATE = "kết luận của v9.0 là ước lượng, còn điều kiện bị che hoặc bị nghi sai"
READ_ONLY = (
    "căn cứ liệt kê chưa đầy đủ: đây là các bản ghi phép kiểm đọc, chưa tách được bản ghi nào quyết định"
)
PARTLY = "bản ghi ngoài quyền của bạn không được liệt kê"
NO_RECORD = "không có bản ghi căn cứ nào trong phần bạn được xem"
NOT_LISTED = "không liệt kê căn cứ vì phép kiểm này ngoài quyền của bạn"
ORDER = {
    RIGHT: "đúng thứ tự",
    WRONG: "không thấy đúng thứ tự",
    UNK: "chưa nói được thứ tự",
    OFF: "không có gì để xét",
}


class Ground(NamedTuple):
    """One event that called for the duty and the records that settle it, or, without a verdict, the
    records the check reads about one object."""

    offer: str | None
    verdict: str | None
    events: tuple[str | None, ...]


class Record(NamedTuple):
    code: str
    clause: str
    rule: str  # the confirmed rule, else the control of v9.0, else the duty nobody linked
    version: str  # of the rule: it changes with every field of it
    applies: str
    order: str
    blocked: tuple[str, ...]
    basis: str
    score: float | None
    grounds: tuple[Ground, ...] = ()
    named: bool = False  # may this person read identifiers
    title: str = ""  # what a control of v9.0 checks
    also: tuple[tuple[str, str], ...] = ()  # (rule, version) of the other rules of this control
    limits: tuple[str, ...] = ()  # why the grounds are not all there is

    @property
    def concluded(self) -> bool:
        return self.applies == YES and self.order in (RIGHT, WRONG) and not self.blocked

    def line(self) -> str:
        parts = [f"{self.code} · {self.clause} · {self.applies}", ORDER[self.order]]
        parts += [f"quy tắc {self.rule} bản {self.version}" + (f": {self.title}" if self.title else "")]
        parts += [f"cùng xét quy tắc {r} bản {v}" for r, v in self.also]
        parts += [f"còn vướng: {', '.join(self.blocked)}"] if self.blocked else []
        parts += [self.basis] if self.basis else []
        parts += [f"điểm v9.0 {self.score:.2f}, {SCORE}"] if self.score is not None and self.blocked else []
        parts += [self._ground(i, g) for i, g in enumerate(self.grounds, 1)]
        parts += self.limits
        return "; ".join(parts) + (". Đã kết luận." if self.concluded else ". Chưa kết luận.")

    def _ground(self, i: int, g: Ground) -> str:
        ids = ", ".join(e or "bản ghi không mã" for e in g.events)
        what = f"{g.offer or 'hồ sơ'}: {ids}" if self.named else f"đối tượng {i}: {len(g.events)} bản ghi"
        return what + (f" ({ORDER[g.verdict]})" if g.verdict else "")


def _reads(d: desk.Desk, code: str) -> frozenset[str]:
    found = desk.reads(d, code) | {a for c in d.checks if c.rule.id == code for a in c.activities}
    return found | {a for c in d.choices if c.id == code for r in c.rules for a in r.activities}


def _read_records(view: actions.Look, acts: frozenset[str]) -> tuple[Ground, ...]:
    """The visible records of these activities, one group for each offer and one for the loan."""
    by: dict[str | None, list] = {}
    for r in view.rows:
        if r[ACT] in acts:
            offer = repair.offer(r) if r[ACT].startswith("O_") else None
            by.setdefault(offer, []).append(identifier(r.get("EventID")))
    return tuple(Ground(o, None, tuple(e)) for o, e in by.items())


def _grounds(
    d: desk.Desk, view: actions.Look, code: str, rule: rules.Rule | None, order: str
) -> tuple[tuple[Ground, ...], tuple[str, ...]]:
    """(grounds, why they are not all). The engine of v10 only speaks where it agrees with the answer."""
    reads = _reads(d, code)
    partly = (PARTLY,) if reads & view.hidden else ()
    if rule is not None and rules.verdict(rule, view.rows) == order:
        found = tuple(Ground(i.offer, i.verdict, e) for i, e in rules.supported(rule, view.rows))
        limits = partly
    else:
        found = _read_records(view, reads)
        limits = (READ_ONLY, *partly) if found else partly
    return found, limits if found else (NO_RECORD, *partly)


def _applies(
    d: desk.Desk, view: actions.Look, code: str, answers: Mapping, scope_: Mapping
) -> tuple[str, bool]:
    """(does the clause apply, is an exception still to be looked into)"""
    if not desk._called(d, view, code, answers):
        return NOTHING, False
    found = desk._exceptions(d, view, code, scope_, scope.APPLIES)
    if any(n in scope_ for n, _ in found):
        return NO, False
    waits = bool(found or desk._exceptions(d, view, code, scope_, scope.OPEN))
    return (OPEN if waits else YES), waits


WORST = (WRONG, UNK, RIGHT, OFF)


def _reread(d: desk.Desk, view: actions.Look, code: str, answers: Mapping[str, str]) -> str | None:
    """The verdict under the answers of policy, where one of them is not what v9.0 assumes. The same rule
    as actions._concluded, so that the verdict and the next step never contradict each other."""
    note = view.notes.get(code)
    if note is None or note.status != layer.DEPENDS or any(q not in answers for q in note.questions):
        return None
    if all(answers[q] == d.book[q].now for q in note.questions):
        return None
    return actions._under(view, code, d.book, answers)


def _order(
    d: desk.Desk,
    view: actions.Look,
    code: str,
    check: lawcheck.Check | None,
    answers: Mapping,
    held: Sequence[str],
) -> str:
    if check is not None:
        return lawcheck.verdict(view, check, lawcheck._taken(check, answers))[0]
    if code not in view.levels:  # a duty v9.0 does not check
        return UNK
    if (other := _reread(d, view, code, answers)) is not None:
        return other
    level, said, _ = view.levels.get(code, ("", UNK, None))
    return said if level == CONCLUDED else actions.searched(view, code, held) or UNK


def _blocked(
    steps: Sequence[actions.Step], order: str, rule: rules.Rule | None, view: actions.Look
) -> list[str]:
    runs = bool(rule and rules.deadlines(rule, view.rows))
    out = [RUNNING if runs and s.kind == actions.CONFIRM else WHY[s.kind] for s in steps]
    if order == WRONG and rule and any(i.missing for i in rules.instances(rule, view.rows)):
        out.append(MISSING)
    return out


def _effective(check: lawcheck.Check, answers: Mapping[str, str]) -> rules.Rule:
    """The rule under the readings policy has taken."""
    taken = lawcheck._taken(check, answers)
    return lawcheck._read(check.rule, [v for n, v in check.readings.items() if taken.get(n) == "có"])


def _identity(
    d: desk.Desk, code: str, check: lawcheck.Check | None, answers: Mapping[str, str]
) -> tuple[str, str, str]:
    """(rule, version, what it checks). The version changes with every field of the rule."""
    if check is not None:
        read = _effective(check, answers)
        return check.rule.id, key([repr(read), sorted(check.readings)])[:12], ""
    if code in catalog():
        return code, key([repr(catalog()[code])])[:12], SHORT[code]
    choice = next(c for c in d.choices if c.id == code)
    return code, key([repr(choice.rules)])[:12], choice.ask


def _basis(view: actions.Look, code: str, check: lawcheck.Check | None, order: str) -> str:
    level = view.levels.get(code, ("",))[0]
    estimate = False
    if check is None and level == CONCLUDED:
        found = view.findings[code]
        estimate = not (found.judged.supported and found.judged.verdict == found.verdict)
    if order != WRONG:
        return ESTIMATE if estimate and order == RIGHT else ""
    if level == CONCLUDED and (check is None or check.control is not None):
        return MEASURED
    return SEARCHED if check is None else NO_BASIS


def _blockers(
    d: desk.Desk,
    view: actions.Look,
    code: str,
    check: lawcheck.Check | None,
    said: tuple[Mapping[str, str], Sequence[str], Mapping[str, str]],
    applies: tuple[str, bool],
    order: str,
) -> list[str]:
    answers, held, scope_ = said
    rule = check.rule if check else rules.catalogue().get(code)
    steps = [s for f in desk._one(d, view, code, answers, held, scope_) for s in f]
    blocked = [EXCEPTION] if applies[1] else []
    if not any(s.kind == actions.SCOPE for s in steps) and applies[0] != NO:
        blocked += _blocked(steps, order, rule, view)
    if {code, check.rule.id if check else code} & set(held) and order == WRONG:
        blocked = [b for b in blocked if b not in (PAPER, MISSING)]  # somebody has compared the paper
    return list(dict.fromkeys(blocked))


def _record(
    d: desk.Desk,
    view: actions.Look,
    code: str,
    said: tuple[Mapping[str, str], Sequence[str], Mapping[str, str]],
    named: bool,
) -> Record:
    answers, held, scope_ = said
    # Of several rules for one control the worst one decides, whatever their order.
    mine = [c for c in d.checks if c.name == code] or [None]
    check = min(mine, key=lambda c: WORST.index(_order(d, view, code, c, answers, held)))
    applies = _applies(d, view, code, answers, scope_)
    order = OFF if applies[0] == NOTHING else _order(d, view, code, check, answers, held)
    rule, version, title = _identity(d, code, check, answers)
    reader = _effective(check, answers) if check else rules.catalogue().get(code)
    nothing = applies[0] == NOTHING
    reread = check is None and _reread(d, view, code, answers) is not None
    grounds, limits = ((), ()) if nothing else _grounds(d, view, code, reader, order)
    return Record(
        code,
        desk._clauses(d)[code],
        rule,
        version,
        applies[0],
        order,
        tuple(_blockers(d, view, code, check, said, applies, order)),
        ANSWERED if reread else _basis(view, code, check, order),
        None if reread else view.levels.get(code, ("", None, None))[2],
        grounds,
        named,
        title,
        tuple(_identity(d, code, c, answers)[:2] for c in mine if c is not None and c is not check),
        limits,
    )


def _unheard(d: desk.Desk, code: str, why: str, limits: tuple[str, ...]) -> Record:
    """A check nothing is said about: its public rule and the reason, the same for every loan."""
    check = next((c for c in d.checks if c.name == code), None)
    rule, version, title = _identity(d, code, check, {})
    clause = desk._clauses(d)[code]
    return Record(code, clause, rule, version, OPEN, UNK, (why,), "", None, title=title, limits=limits)


def trace(
    d: desk.Desk,
    rows: Sequence[Mapping],
    access: rights.Access,
    codes: Sequence[str],
    answers: Mapping[str, str],
    held: Sequence[str] = (),
    scope_: Mapping[str, str] = desk.NOTHING,
) -> list[Record]:
    """One record for each check, in the order asked. A masked check says so and nothing about the loan."""
    view, (open_, _) = desk._look(d, rows, access), desk._split(d, access, codes)
    names = {"EventID", "OfferID"}
    named = d.grants is not None and names <= fields.held(d.grants, access, fields.VALUE)
    said = (answers, held, scope_)
    out = []
    for c in codes:
        if c not in open_:
            out.append(_unheard(d, c, RIGHTS, (NOT_LISTED,)))
        elif c in catalog() and c not in view.levels:  # R06
            out.append(_unheard(d, c, NOT_CHECKED, (NO_RECORD,)))
        else:
            out.append(_record(d, view, c, said, named))
    return out


def say(
    d: desk.Desk,
    cases: Mapping[str, Sequence[Mapping]],
    who: tuple[str, str, str],  # person, purpose, case
    codes: Sequence[str],
    answers: Mapping[str, str],
    held: Sequence[str] = (),
    scope_: Mapping[str, str] = desk.NOTHING,
) -> list[str]:
    """The records as lines, for whoever `desk.ask` would answer. Nothing for anybody else."""
    person, purpose, case = who
    rows = intake.alone(case, cases)
    access = rights.decide(d.policy, person, purpose, rows)
    if access is None or intake.refusal(rows):
        return []
    return [r.line() for r in trace(d, rows, access, codes, answers, held, scope_) if r.applies != NOTHING]
