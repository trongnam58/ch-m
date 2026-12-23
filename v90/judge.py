"""Verdicts on a repaired view, and what the view can show about them.

`mend` repairs a view once. `judge` then names, for each rule, the verdict all possible
logs share, what the v8.8 assumptions say about it on the first of them, the verdict the
visible events alone would give, and how the repair touched the rule.

`Sight` says which verdicts the view can show when types are withheld. gate.py decides what
follows from that. "Satisfied" needs every type the rule reads; for a chain rule that is
every type, because any event can stand between the two. "Does not apply" needs the
trigger in sight and absent.
"""

from collections.abc import Mapping, Sequence
from functools import cache
from typing import NamedTuple

from . import repair
from .base import gate as gate89
from .base import judge as judge89
from .core import sql as controls
from .core.graph import ACT, CREATE, catalog
from .logic import invariants
from .logic.assumptions import NO, OFF, UNK, YES, activities, roles

CHAINS = frozenset(k for k, r in catalog().items() if r.template.startswith("Chain"))
CALL = "W_Call after offers"
SENDINGS = ("O_Sent (mail and online)", "O_Sent (online only)")
CAP = "cap"  # more possible logs than were tried


class Sight(NamedTuple):
    satisfied: bool
    inactive: bool

    def allows(self, verdict: str) -> bool:
        return {YES: self.satisfied, OFF: self.inactive}.get(verdict, True)


class Mended(NamedTuple):
    rows: Sequence[Mapping]  # what the viewer sees
    hidden: frozenset  # activity types the policy withholds
    visible: Mapping  # rule -> SQL verdict on the visible events
    shared: Mapping  # rule -> verdict all possible logs share
    notes: frozenset
    log: list  # the first possible log
    seen: judge89.Observation  # of that log
    bare: bool  # an offer in it was never sent although its same-instant group is on record


class Finding(NamedTuple):
    rule: str
    verdict: str
    judged: judge89.Finding  # on the first possible log
    visible: str
    tags: tuple
    sight: Sight


@cache
def _reads(code: str) -> frozenset:
    return activities(code) | {repair.APP}


@cache
def _trigger(code: str) -> frozenset:
    rule = catalog()[code]
    return frozenset((rule.a, rule.b)) if code == "R10" else frozenset(roles(rule)[:1])


def sight(code: str, hidden: frozenset, present: frozenset) -> Sight:
    whole = not hidden if code in CHAINS else hidden.isdisjoint(activities(code))
    absent = _trigger(code).isdisjoint(hidden | present)
    return Sight(whole, whole or absent)


def mend(rows: Sequence[Mapping], hidden: frozenset, known: repair.Dependencies) -> Mended:
    shared, notes, log = repair.verdicts(rows, known)
    visible = controls.sql(rows, True) if rows else {}
    bare = any(set(g.partners) == set(SENDINGS) for g in repair.gaps(log, known.same))
    return Mended(rows, hidden, visible, shared, frozenset(notes), log, judge89.observe(log, hidden), bare)


def _unsent(log):
    sent = {repair.offer(r) for r in log if r[ACT] in SENDINGS}
    return None in sent or any(r[ACT] == CREATE and repair.offer(r) not in sent for r in log)


def _tags(code, verdict, m):
    out = {kind for kind, act in m.notes if act in _reads(code) or kind == CAP}
    if verdict == NO and SENDINGS[0] in repair.NEED.get(code, ()) and _unsent(m.log):
        out.add("group without sending" if m.bare else "no trace")
    if verdict == NO and code == "R12" and not any(r[ACT] == CALL for r in m.log):
        out.add("unexplained")
    return tuple(sorted(out))


def judge(m: Mended, model: invariants.Model) -> dict[str, Finding]:
    """One finding per rule. R06 has no reference verdict and is never repaired."""
    present = frozenset(r[ACT] for r in m.rows)
    out = {}
    for code, f in judge89.judge(m.seen, model).items():
        verdict = m.shared.get(code, UNK)
        out[code] = Finding(
            code,
            verdict,
            f,
            m.visible.get(code, UNK),
            _tags(code, verdict, m),
            sight(code, m.hidden, present),
        )
    return out


def signature(f: Finding) -> tuple:
    """The shape of a finding: no case content and no identifier."""
    rule, verdict, supported, *rest, _ = gate89.signature(f.judged)
    return (rule, f.verdict, supported and verdict == f.verdict, *rest, f.sight, f.visible, f.tags)
