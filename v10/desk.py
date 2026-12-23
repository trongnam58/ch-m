"""One person asks what to do next about one case. Access and logging are those of v9.0."""

import uuid
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from openlaw.questions import Question
from v90 import facts, repair
from v90.base import facts as facts89
from v90.base import rights, service
from v90.base.gate import SCORED
from v90.base.kg import READ, Knowledge
from v90.core.graph import catalog, key
from v90.gate import Gate
from v90.logic.invariants import Model

from . import actions
from .actions import Step
from .store import Answers

SAY = {
    actions.ASK_POLICY: "Hỏi người phụ trách chính sách, một lần cho mọi hồ sơ: {why}",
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


class Desk(NamedTuple):
    policy: rights.Policy
    model: Model
    known: repair.Dependencies
    gate: Gate
    book: Mapping[str, Question]
    proofs: Mapping[str, str]  # control -> document the log cannot replace
    exceptions: Mapping[str, Sequence[Mapping]]  # clause -> confirmed exceptions


def desk(
    world: facts.World,
    policy: rights.Policy,
    gate: Gate,
    book: Mapping[str, Question],
    proofs: Mapping[str, str],
    exceptions: Mapping[str, Sequence[Mapping]],
) -> Desk:
    clean = world.base.clean
    return Desk(policy, facts89.mined(clean), repair.mine(clean.values()), gate, book, proofs, exceptions)


def say(step: Step, waiting: bool = False) -> str:
    text = WAITING if waiting else SAY[step.kind]
    offers = f" của {len(step.offers)} offer" if step.offers else ""
    return f"[{', '.join(step.rules)}] " + text.format(what=", ".join(step.what), why=step.why, offers=offers)


def work(
    d: Desk,
    rows: Sequence[Mapping],
    access: rights.Access,
    codes: Sequence[str],
    answers: Mapping[str, str],
    held: Sequence[str],
) -> list[Step]:
    """The merged first steps of these checks, from the person's own view."""
    vocabulary = d.policy.vocabulary | READ
    hidden = rights.hidden(access, vocabulary)
    view = actions.look(rights.view(rows, access), hidden, d.known, d.model, d.gate, d.book)
    graph = Knowledge(d.policy)
    found = [actions.steps(view, c, graph, d.book, answers, d.proofs, held) for c in codes]
    # A question of policy concerns the reading, so all of them are put at once. Records come one by one.
    return actions.merged(s for f in found for s in (f if f and f[0].kind == actions.ASK_POLICY else f[:1]))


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
) -> list[str]:
    who, rows = (uuid.uuid4().hex, person, purpose, case), cases.get(case, [])

    def note(event: str, **detail) -> None:
        ledger.add(who[0], event, *who[1:], **detail)

    note(service.ASKED)
    access, version = rights.decide(d.policy, person, purpose, rows), rights.version(d.policy)
    note(service.ALLOWED if access else service.DENIED, policy=version, role=access.role if access else None)
    if access is None:
        note(service.CLOSED)
        return [service.REFUSED]
    codes = [rule] if rule else list(SCORED)
    note(service.FETCHED)
    found = work(d, rows, access, codes, answers.current(), held)
    note(service.CHECKED, refused_wording=[])
    # `new` depends only on public questions raised before, by whichever case.
    new = answers.raise_once(s.what[0] for s in found if s.kind == actions.ASK_POLICY)
    text = [say(s, s.kind == actions.ASK_POLICY and s.what[0] not in new) for s in found] or [DONE]
    for clause in dict.fromkeys(catalog()[c].clause for c in codes) if rule else ():
        text += [
            f"Trước hết xem {clause} có áp dụng không: {x['quote']}" for x in d.exceptions.get(clause, ())
        ]
    note(service.ANSWERED, digest=key(text))
    note(service.CLOSED)
    return text
