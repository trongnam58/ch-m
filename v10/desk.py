"""One person asks what to do next about one case. Access and logging are those of v9.0."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import NamedTuple

from openlaw.questions import Question
from v90 import facts, repair
from v90.base import facts as facts89
from v90.base import rights, service
from v90.base.gate import CONCLUDED, SCORED
from v90.base.kg import READ, Knowledge
from v90.core.graph import ACT, catalog, key
from v90.gate import Gate
from v90.logic.assumptions import OFF, activities
from v90.logic.invariants import Model

from . import actions, fields, intake, lawcheck, scope, study
from .actions import Step
from .store import Answers

SAY = {
    actions.ASK_POLICY: "Hỏi người phụ trách chính sách, một lần cho mọi hồ sơ: {why}",
    actions.DECIDE: "Phiếu duyệt chưa có quyết định cho {what}: {why} Người duyệt cần điền có hoặc không.",
    actions.SCOPE: "Có thể nằm ngoài phạm vi luật. {why}",
    actions.ROUTE: "Chuyển cho vai trò {what}. {why}",
    actions.FIND_RECORD: "Tìm bản ghi {what}{offers}. {why}",
    actions.CHECK_LINK: "Xác minh {what} thuộc offer nào. {why}",
    actions.CHECK_TIME: "Xác minh thời điểm của {what}{offers}. {why}",
    actions.CHECK_RECORD: "Đối chiếu bản ghi {what}{offers} với nguồn. {why}",
    actions.CONFIRM: "Đối chiếu chứng từ. {why}",
    actions.PROOF: "Xem tài liệu: {what} {why}",
}
WAITING = "Đã hỏi người phụ trách chính sách, đang chờ trả lời: {why}"
DONE = "Không còn việc nào cần làm thêm trong phần bạn được xem."
UNKNOWN_PROOF = (
    "Nhật ký đúng thứ tự ở {rules}, nhưng chưa có quy tắc đã duyệt nào cho biết chứng từ cần xem. "
    "Đây chưa phải kết luận đủ bằng chứng."
)
OUTSIDE = "{rules}: hồ sơ đã được ghi là nằm ngoài {clause} theo {code}, không xét tiếp."
SETTLE = 'Xem xong ngoại lệ thì ghi --scope "mã=trong" hoặc "mã=ngoài", với mã là: {codes}.'
QUARANTINED = "Hồ sơ này đang được cách ly vì dữ liệu nguồn lẫn hoặc thiếu mã, chưa kiểm được. {why}"
NOTHING: Mapping[str, str] = {}
RELIED_ON = frozenset((actions.CONFIRM, actions.PROOF))


class Desk(NamedTuple):
    policy: rights.Policy
    model: Model
    known: repair.Dependencies
    gate: Gate
    book: Mapping[str, Question]
    checks: Sequence[lawcheck.Check]  # the rules a person confirmed
    exceptions: Mapping[str, Sequence[Mapping]]  # clause -> confirmed exceptions
    choices: Sequence[study.Choice] = ()  # duties that wait for one way to link them
    grants: fields.Grants | None = None  # None: rights on whole events only, as in v10.1


def desk(
    world: facts.World,
    policy: rights.Policy,
    gate: Gate,
    book: Mapping[str, Question],
    checks: Sequence[lawcheck.Check],
    exceptions: Mapping[str, Sequence[Mapping]],
    choices: Sequence[study.Choice] = (),
    grants: fields.Grants | None = None,
) -> Desk:
    clean = world.base.clean
    mined = facts89.mined(clean), repair.mine(clean.values())
    return Desk(policy, *mined, gate, book, checks, exceptions, choices, grants)


def say(step: Step, waiting: bool = False) -> str:
    text = WAITING if waiting else SAY[step.kind]
    offers = f" của {len(step.offers)} offer" if step.offers else ""
    return f"[{', '.join(step.rules)}] " + text.format(what=", ".join(step.what), why=step.why, offers=offers)


def _look(d: Desk, rows: Sequence[Mapping], access: rights.Access) -> actions.Look:
    intake.require(rows)  # the whole case, not only the part this person sees
    hidden = rights.hidden(access, d.policy.vocabulary | READ)
    seen = fields.view(rights.view(rows, access), access, d.grants)
    return actions.look(seen, hidden, d.known, _model(d, access), d.gate, d.book)


def _model(d: Desk, access: rights.Access) -> Model:
    """What dev taught, without the masked fields: a mask is no sign that a record is damaged."""
    if d.grants is None:
        return d.model
    seen = fields.kept(d.grants, access)
    return replace(
        d.model,
        signs=frozenset(s for s in d.model.signs if s[0] in seen),
        positive=frozenset(p for p in d.model.positive if p[1] in seen),
    )


def reads(d: Desk, code: str) -> frozenset[str]:
    """Every activity a check looks at."""
    found = {a for c in d.checks if c.name == code for a in c.activities}
    return frozenset(found | (set(activities(code)) if code in catalog() else set()))


def _closed(d: Desk, access: rights.Access, code: str) -> Step | None:
    """The only thing to say on a check that reads a masked field: who may answer. The same for every
    case, so that asking tells nothing about this one."""
    needs = fields.needed(code, d.checks)
    if d.grants is None or (why := fields.masked(d.grants, access, needs)) is None:
        return None
    acts = reads(d, code)
    roles = Knowledge(d.policy).holders(acts) if acts <= d.policy.vocabulary else []
    return Step(actions.ROUTE, (fields.able(d.grants, roles, needs),), (), (code,), why)


def _clauses(d: Desk) -> dict[str, str]:
    old = {k: r.clause for k, r in catalog().items()}
    return old | {c.id: c.clause for c in d.choices} | {c.name: c.clause for c in d.checks}


def codes_of(exceptions: Mapping[str, Sequence[Mapping]]) -> dict[str, str]:
    """quote of a confirmed exception -> its code. Two sentences of one paragraph get two codes."""
    by: dict[str, list[str]] = {}
    for x in (x for found in exceptions.values() for x in found):
        same = by.setdefault(f"{x['source']}{x.get('point', '')}", [])
        if x["quote"] not in same:
            same.append(x["quote"])
    return {q: f"{c}/{i}" if len(qs) > 1 else c for c, qs in by.items() for i, q in enumerate(qs, 1)}


def _exceptions(d: Desk, view: actions.Look, code: str, scope_: Mapping[str, str], state: str) -> list:
    """(code, exception) in this state on this loan: settled by a person, or else by what is on record."""
    named = codes_of(d.exceptions)
    found = [(named[x["quote"]], x) for x in d.exceptions.get(_clauses(d)[code], ())]
    return [(n, x) for n, x in found if scope_.get(n, scope.state(x["quote"], view.rows)) == state]


def _unpicked(d: Desk, view: actions.Look, code: str) -> list[Step]:
    """One question for each duty nobody has linked in exactly one way, if this loan calls for it."""
    there = {r[ACT] for r in view.rows}
    return [
        Step(actions.DECIDE, (c.id,), (), (code,), c.ask)
        for c in d.choices
        if code in (c.id, *c.controls) and any(there & set(r.trigger) for r in c.rules)
    ]


def _found(
    d: Desk, view: actions.Look, code: str, answers: Mapping[str, str], held: Sequence[str]
) -> list[list[Step]]:
    """The steps of one check inside its clause, for each confirmed rule that stands for it."""
    if code in _only_choices(d):
        return [f for f in [_unpicked(d, view, code)] if f]
    mine = [c for c in d.checks if c.name == code]
    kinds = {(c.document, c.claims, repr(c.partial)) for c in mine if c.document}
    mine = [c._replace(shared=len(kinds) > 1) for c in mine]
    graph, asked = Knowledge(d.policy), lawcheck.book(d.checks)
    # v9.0 first says whether the records are good enough. The confirmed rules take over from there, or
    # where the doubt is about a reading that a person accepted and not about a record.
    ready = [c for c in mine if c.control is None or view.levels[code][0] == CONCLUDED]
    ready = ready or [c for c in mine if lawcheck.settles(view, c, answers)]
    ready = ready or (mine if mine and actions.searched(view, code, held) else [])
    if ready:
        found = [lawcheck.steps(view, c, graph, asked, answers, held) for c in ready]
        return found + [f for f in [_unpicked(d, view, code)] if f]
    blank = [s for c in mine for s in lawcheck.undecided(view, c, answers)] + _unpicked(d, view, code)
    return [actions.named(view, code, actions.steps(view, code, graph, d.book, answers, held)) + blank]


def _called(d: Desk, view: actions.Look, code: str, answers: Mapping[str, str]) -> bool:
    """Does this loan call for the clause, by what the person may see? Papers already seen do not count."""
    kinds = {s.kind for f in _found(d, view, code, answers, ()) for s in f}
    if kinds:
        return kinds != {actions.ROUTE}
    mine, there = [c for c in d.checks if c.name == code], {r[ACT] for r in view.rows}
    if mine:
        return any(there & set(c.rule.trigger) for c in mine)
    if code in _only_choices(d):
        return False
    return view.levels[code][0] == CONCLUDED and view.levels[code][1] != OFF


def _one(
    d: Desk,
    view: actions.Look,
    code: str,
    answers: Mapping[str, str],
    held: Sequence[str],
    scope_: Mapping[str, str],
) -> list[list[Step]]:
    """The steps of one check. Whether the clause applies at all comes first and is settled by itself:
    having seen the document of the check does not settle it."""
    out = _exceptions(d, view, code, scope_, scope.APPLIES)
    if not out or not _called(d, view, code, answers):
        return _found(d, view, code, answers, held)
    if any(n in scope_ for n, _ in out):
        return []  # a person has put this loan outside the clause
    return [[Step(actions.SCOPE, (n,), (), (code,), f"{x['source']}: {x['quote']}") for n, x in out]]


def _first(found: Sequence[Step]) -> list[Step]:
    """Records come one by one. A question about a reading is for all cases, so all are put at once."""
    now = [s for s in found if s.kind != actions.DECIDE]
    now = now if now and now[0].kind == actions.ASK_POLICY else now[:1]
    return [*now, *(s for s in found if s.kind == actions.DECIDE)]


def _split(d: Desk, access: rights.Access, codes: Sequence[str]) -> tuple[list[str], list[Step]]:
    """(the checks this person may hear about, where to take the others)"""
    shut = {c: s for c in codes if (s := _closed(d, access, c))}
    return [c for c in codes if c not in shut], list(shut.values())


def _work(
    d: Desk,
    view: actions.Look,
    codes: Sequence[str],
    answers: Mapping,
    held: Sequence[str],
    scope_: Mapping[str, str],
    shut: Sequence[Step] = (),
) -> list[Step]:
    found = [f for code in codes for f in _one(d, view, code, answers, held, scope_) if f]
    return actions.merged([*(s for f in found for s in _first(f)), *shut])


def work(
    d: Desk,
    rows: Sequence[Mapping],
    access: rights.Access,
    codes: Sequence[str],
    answers: Mapping[str, str],
    held: Sequence[str],
    scope_: Mapping[str, str] = NOTHING,
) -> list[Step]:
    """The merged first steps of these checks, from the person's own view. `scope_`: code of an
    exception -> scope.APPLIES or scope.CLEAR, as a person settled it for this loan."""
    view, (open_, shut) = _look(d, rows, access), _split(d, access, codes)
    return _work(d, view, open_, answers, held, scope_, shut)


def _only_choices(d: Desk) -> list[str]:
    """Duties v9.0 does not check and nobody has linked yet."""
    return [c.id for c in d.choices if not c.controls]


def names(d: Desk) -> list[str]:
    """Every check: the controls of v9.0, the confirmed rules it has no control for, and what waits."""
    return [*SCORED, *(c.name for c in d.checks if c.control is None), *_only_choices(d)]


def _relied_on(d: Desk, view: actions.Look, code: str, answers: Mapping[str, str]) -> bool:
    """Is there a conclusion on this check to act on, or was there one before its papers were seen?"""
    found = [_first(f) for f in _found(d, view, code, answers, ()) if f]
    if found:
        return any(s.kind in RELIED_ON for f in found for s in f)
    return any(c.name == code for c in d.checks) and _called(d, view, code, answers)


def _scopes(
    d: Desk, view: actions.Look, codes: Sequence[str], answers: Mapping[str, str], scope_: Mapping[str, str]
) -> tuple[list[str], set[str]]:
    """(what is still to be said about the scope, the checks a person put outside their clause)"""
    out, left, waits = [], {}, {}
    for c in (c for c in codes if _clauses(d)[c] in d.exceptions):
        applies = _exceptions(d, view, c, scope_, scope.APPLIES)
        if applies and _called(d, view, c, answers):
            settled = [n for n, _ in applies if n in scope_]
            for n in settled:
                left.setdefault((n, _clauses(d)[c]), []).append(c)
            waits |= dict.fromkeys(() if settled else (n for n, _ in applies))
        elif not applies and _relied_on(d, view, c, answers):
            for n, x in _exceptions(d, view, c, scope_, scope.OPEN):
                waits[n] = None
                out.append(f"Trước hết xem {_clauses(d)[c]} có áp dụng không: {x['source']}, {x['quote']}")
    ended = [OUTSIDE.format(rules=", ".join(cs), clause=cl, code=n) for (n, cl), cs in left.items()]
    guide = [SETTLE.format(codes=", ".join(waits))] if waits else []
    return ended + guide + list(dict.fromkeys(out)), {c for cs in left.values() for c in cs}


def _notes(
    d: Desk,
    view: actions.Look,
    codes: Sequence[str],
    found: Sequence[Step],
    answers: Mapping[str, str],
    scope_: Mapping[str, str],
) -> list[str]:
    """What the steps do not say: the scope nobody has settled, and orders nothing backs yet."""
    out, gone = _scopes(d, view, codes, answers, scope_)
    backed = {c.name for c in d.checks} | {*_only_choices(d)} | {c for s in found for c in s.rules} | gone
    # Concluded, called for and without a step: right, also when only an answer of policy made it so.
    bare = [
        c for c in codes if c not in backed and view.levels[c][0] == CONCLUDED and view.levels[c][1] != OFF
    ]
    return out + ([UNKNOWN_PROOF.format(rules=", ".join(bare))] if bare else [])


def ask(
    d: Desk,
    cases: Mapping[str, list],
    ledger: service.Ledger,
    answers: Answers,
    person: str,
    purpose: str,
    case: str,
    rule: str | None = None,
    held: Sequence[str] = (),
    scope_: Mapping[str, str] = NOTHING,
) -> list[str]:
    who, rows = (uuid.uuid4().hex, person, purpose, case), intake.alone(case, cases)

    def note(event: str, **detail) -> None:
        ledger.add(who[0], event, *who[1:], **detail)

    note(service.ASKED)
    access, version = (rights.decide(d.policy, person, purpose, rows), rights.version(d.policy))
    broken = intake.refusal(rows)
    if broken and access and access.role != rights.AUDITOR:
        access = None  # the record that makes this person part of the case may be another case's
    note(service.ALLOWED if access else service.DENIED, policy=version, role=access.role if access else None)
    if access is None:
        note(service.CLOSED)
        return [service.REFUSED]
    if broken:
        text = [QUARANTINED.format(why=broken)]
        note(service.FETCHED)
        note(service.CHECKED, refused_wording=[])
        note(service.ANSWERED, digest=key(text))
        note(service.CLOSED)
        return text
    view, (codes, shut) = (_look(d, rows, access), _split(d, access, [rule] if rule else names(d)))
    note(service.FETCHED)
    said = answers.current()
    found = _work(d, view, codes, said, held, scope_, shut)
    note(service.CHECKED, refused_wording=[])
    # `new` depends only on public questions raised before, by whichever case.
    new = answers.raise_once(s.what[0] for s in found if s.kind == actions.ASK_POLICY)
    text = [say(s, s.kind == actions.ASK_POLICY and s.what[0] not in new) for s in found]
    text = (text + _notes(d, view, codes, found, said, scope_)) or [DONE]
    note(service.ANSWERED, digest=key(text))
    note(service.CLOSED)
    return text
