"""The next requests of one loan or of a whole batch, ranked, for the screen. It asks nobody.

Every loan that is looked at leaves the same entries in the access log as `next` does.
"""

import uuid
from collections.abc import Mapping, Sequence
from fractions import Fraction

from v90.base import rights, service
from v90.core.graph import key

from . import actions, choose, desk, intake, session
from .choose import Action, Known
from .session import Loan, Setting


class _Log:
    def __init__(self, s: Setting, version: str, ledger: service.Ledger, batch: bool):
        self.s, self.version, self.ledger, self.batch = s, version, ledger, batch
        self.open: dict[str, str] = {}

    def _add(self, name: str, case: str, event: str, **detail) -> None:
        self.ledger.add(name, event, self.s.person, self.s.purpose, case, **detail)

    def asked(self, case: str, access: rights.Access | None) -> None:
        name, role = uuid.uuid4().hex, access.role if access else None
        self._add(name, case, service.ASKED)
        self._add(name, case, service.ALLOWED if access else service.DENIED, policy=self.version, role=role)
        if access:
            self.open[case] = name
        else:
            self._add(name, case, service.CLOSED)

    def told(self, text: Sequence[str]) -> None:
        """In a batch the entry of a loan holds a digest of its own lines only, so that it tells nothing of
        the others."""
        alone = len(self.open) == 1 and not self.batch
        for case, name in self.open.items():
            self._add(name, case, service.FETCHED)
            self._add(name, case, service.CHECKED, refused_wording=[])
            self._add(
                name,
                case,
                service.ANSWERED,
                digest=key(list(text) if alone else [x for x in text if x.startswith(f"{case}: ")]),
            )
            self._add(name, case, service.CLOSED)


def _line(a: Action, batch: bool, waiting: set[str]) -> str:
    where = ""
    if batch:
        shared = a.step.kind in choose.SHARED
        where = f"{len({u.case for u in a.serves})} hồ sơ: " if shared else f"{a.serves[0].case}: "
    asked = a.step.kind == actions.ASK_POLICY and a.step.what[0] in waiting
    return f"{where}{desk.say(a.step, asked)} {choose.why(a)}"


def lines(
    s: Setting,
    cases: Mapping[str, Sequence[Mapping]],
    names: Sequence[str],
    known: Known,
    ledger: service.Ledger,
) -> list[str]:
    """One name asks about that loan. Several are a batch: loans that are not this person's are passed
    over without a word, and one line at the end counts nothing about them."""
    d, batch = s.desk(), len(names) != 1
    log = _Log(s, rights.version(d.policy), ledger, batch)
    loans, broken = {}, []
    for case in names:
        rows = intake.alone(case, cases)
        access, why = (rights.decide(d.policy, s.person, s.purpose, rows), intake.refusal(rows))
        if why and access and access.role != rights.AUDITOR:
            access = None  # as in desk.ask: the record that makes them part of it may be another case's
        if access or not batch:
            log.asked(case, access)
        if access and why:
            broken.append((f"{case}: " if batch else "") + desk.QUARANTINED.format(why=why))
        elif access:
            loans[case] = Loan(rows, rows, known)
    if not loans and not broken:
        return [service.REFUSED]
    text = broken + (_ranked(s, d, loans, batch) if loans else [])
    log.told(text)
    return text


def _ranked(s: Setting, d: desk.Desk, loans: Mapping[str, Loan], batch: bool) -> list[str]:
    may = session.allowed(s, d, loans)
    open_ = session.duties(s, d, loans, may, {})
    waiting = set(s.answers.waiting())
    valid = s.pick(open_, s.costs)
    asked = [a for a in valid if a.step.kind == actions.ASK_POLICY]
    within = [a for a in valid if s.budget == float("inf") or a.cost <= Fraction(str(s.budget))]
    s.answers.raise_once(a.step.what[0] for a in within if a in asked)
    out = [f"{len(open_)} nghĩa vụ còn mở trong phần bạn được xem, {len(valid)} việc có thể làm ngay."]
    out += [_line(a, batch, waiting) for a in within]
    return out if within else [*out, f"Dừng: {session.stop(open_, valid, may)}."]
