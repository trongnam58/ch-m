"""The v8.9 desk on repaired views, and a session that may add the breach answer.

The desk still answers only from what the person sees. The breach answer is a separate line
from breach.py. It never enters the packet, so it is never sent to a language model, and
the access log records that it was given, not what it said.
"""

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import NamedTuple

from . import breach
from .base import explain, llm, rights
from .base import judge as judge89
from .base import service as service89
from .base.gate import CONCLUDED, OPEN
from .core.graph import key
from .gate import Gate
from .judge import CHAINS, Finding, judge, mend
from .logic import invariants, tiers
from .logic.assumptions import ALL, COMPLETE, NO, UNK, activities, atom
from .repair import Dependencies

PROBLEMS = (*service89.PROBLEMS, "breaches")
REPAIRED = "Có tính tới sự kiện suy lại từ dấu vết trong phần được xem{}."
RECORDED = "Kiểm thẳng trên phần được xem ra không đạt, nhưng chưa đủ chắc để kết luận."


def _shown(f: Finding, on_view: judge89.Finding, withheld: frozenset) -> judge89.Finding:
    """What the person is told: gaps and doubts of their own view, verdict after repair."""
    needed = withheld if f.rule in CHAINS else withheld & activities(f.rule)
    extra = {atom(COMPLETE, ALL)} if f.rule in CHAINS and needed else {atom(COMPLETE, a) for a in needed}
    sound = on_view.supported and on_view.verdict == f.verdict
    return replace(
        on_view,
        verdict=f.verdict,
        tier=on_view.tier if sound else tiers.REFUTED,
        hidden=on_view.hidden | (extra if not f.sight.satisfied else frozenset()),
        in_sight=f.sight.satisfied,
    )


class _Unjudged:
    """Stands in for the v8.9 release model, whose levels this desk replaces."""

    @staticmethod
    def level(*_: object) -> tuple:
        return OPEN, UNK, None


class Sight(NamedTuple):
    """The v8.9 fields, then what the words and the queue need from the repaired view."""

    access: rights.Access
    withheld: frozenset
    findings: Mapping
    levels: Mapping
    events: Mapping
    references: Mapping
    judged: Mapping  # rule -> v9.0 finding
    notes: frozenset  # what was repaired


class Desk(service89.Desk):
    def __init__(self, policy: rights.Policy, model: invariants.Model, release: Gate, known: Dependencies):
        super().__init__(policy, model, release)
        self.dependencies = known
        self._visible = service89.Desk(policy, model, _Unjudged())

    def _judged(self, view: Sequence[Mapping], withheld: frozenset) -> tuple[dict, frozenset]:
        mended = mend(view, withheld, self.dependencies)
        return judge(mended, self.model), mended.notes

    def look(self, rows: Sequence[Mapping], access: rights.Access) -> Sight:
        base = self._visible.look(rows, access)
        found, notes = self._judged(rights.view(rows, access), base.withheld)
        shown = {k: _shown(f, base.findings[k], base.withheld) for k, f in found.items()}
        levels = {k: self.release.level(f, bool(base.withheld)) for k, f in found.items()}
        return Sight(*base._replace(findings=shown, levels=levels), found, notes)

    def packet(self, sight: Sight, code: str) -> dict:
        out = super().packet(sight, code)
        found, notes = sight.judged, sight.notes
        said, basis = [], out["facts"].get("basis")
        restored = {a for kind, a in notes if kind == "restored"} & activities(code)
        if restored and sight.levels[code][0] != OPEN:
            # A withheld type is not named: the person may not be told it was there.
            named = sorted(restored - sight.withheld)
            said.append(REPAIRED.format(f": {', '.join(named)}" if named else ""))
        # Where evidence is withheld a missing event says nothing about the process.
        if sight.levels[code][0] == OPEN and found[code].sight.satisfied and found[code].visible == NO:
            said.append(RECORDED)
        if not said:
            return out
        facts = {"verdict": out["facts"]["verdict"], "basis": " ".join([*filter(None, [basis]), *said])}
        return {**out, "facts": facts | {k: v for k, v in out["facts"].items() if k not in facts}}

    def overview(self, sight: Sight) -> dict:
        risk = {k: self.release.probability(f)[NO] for k, f in sight.judged.items()}
        return explain.overview(sight.levels, risk)

    def checker(self, rows: Sequence[Mapping], end: int) -> dict[str, str]:
        """rule -> what the checker says about the whole log as it stood at `end`."""
        found, _ = self._judged(breach.until(rows, end), frozenset())
        said = {k: self.release.level(f, False) for k, f in found.items()}
        return {k: breach.message(v if level == CONCLUDED else UNK) for k, (level, v, _) in said.items()}


class Session(service89.Session):
    """`fixed` and `grants` switch the breach answer on; without them this is the v8.9 session."""

    def __init__(
        self,
        desk: Desk,
        cases: Mapping[str, list],
        ledger: service89.Ledger,
        client: llm.Client | None = None,
        grants: breach.Grants = breach.NONE,
        fixed: breach.Fixed | None = None,
        clock: Callable[[], int] = breach.now,
    ):
        super().__init__(desk, cases, ledger, client)
        self.grants, self.fixed, self.clock = grants, fixed, clock

    def _breach(self, access, case, rows, view, answer) -> tuple[str, bool] | None:
        """(extra line, is it still too early). Its presence depends only on view, policy and date."""
        code = answer.get("rule")
        if self.fixed is None or code is None or answer["packet"].get("level") == CONCLUDED:
            return None
        if not self.grants.allows(self.desk.policy, access, code):
            return None
        end = breach.due(view)
        if end is None or self.clock() < end:
            return breach.waiting(code), True
        said = self.fixed.get(case, code, lambda: self.desk.checker(rows, end)[code])
        return breach.say(code, breach.hushed(said) if self.grants.quiet else said), False

    def ask(self, person: str, purpose: str, case: str, question: str) -> dict:
        who = (uuid.uuid4().hex, person, purpose, case)

        def note(event, **detail):
            self.ledger.add(who[0], event, *who[1:], **detail)

        policy, rows = self.desk.policy, self.cases.get(case, [])
        note(service89.ASKED)
        access = rights.decide(policy, person, purpose, rows)
        if access is None:
            note(service89.DENIED, policy=rights.version(policy), role=None)
            note(service89.CLOSED)
            return {"text": [service89.REFUSED]}
        note(service89.ALLOWED, policy=rights.version(policy), role=access.role)
        view = rights.view(rows, access)
        sight = self.desk.look(rows, access)
        note(service89.FETCHED)
        answer = self._answer(sight, service89.identifiers(view), question)
        note(service89.CHECKED, refused_wording=answer.pop("problems", []))
        # Taken before the extra line: with so few messages, a digest of it could be guessed.
        digest = key(answer)
        extra = self._breach(access, case, rows, view, answer)
        told = {}
        if extra:
            line, waiting = extra
            told = {"breach": answer["rule"], "waiting": waiting, "grants": breach.version(self.grants)}
            answer = {**answer, "text": [*answer["text"], line]}
        note(service89.ANSWERED, digest=digest, **told)
        note(service89.CLOSED)
        return answer


def audit(
    lines: Sequence[Mapping],
    policies: Mapping[str, rights.Policy],
    cases: Mapping[str, list],
    grants: Mapping[str, breach.Grants],
) -> dict:
    """The v8.9 audit, and every breach answer replayed: granted at its time, and not before its date."""
    out = service89.audit(lines, policies, cases)
    role = {
        x["request"]: (policies.get(x["detail"].get("policy")), x["detail"].get("role"))
        for x in lines
        if x["event"] == service89.ALLOWED
    }
    wrong = []
    for x in lines:
        code = x["detail"].get("breach")
        if code is None:
            continue
        policy, name = role.get(x["request"], (None, None))
        given = grants.get(x["detail"].get("grants"))
        if policy is None or given is None:
            wrong.append(x["request"])
            continue
        rows = cases.get(x["case"], [])
        access = rights.Access(x["person"], name, x["purpose"], policy.roles.get(name, frozenset()))
        end = breach.due(rights.view(rows, access))
        too_early = not x["detail"].get("waiting") and (end is None or x["time"] < end)
        if too_early or not given.allows(policy, access, code):
            wrong.append(x["request"])
    return out | {"breaches": wrong}
