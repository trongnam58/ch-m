"""Verdicts on a partial log, with what each one still needs and why it is missing.

The closed-world SQL verdict is computed on the visible part only. v8.8 lists the facts
that verdict relies on. Here a needed fact can fail in two ways, kept apart:

hidden    the policy withholds the activity type, so the viewer cannot rule out an event
doubted   the visible events contradict it, so the log itself looks damaged

Supported verdicts have neither. If the log is sound and the mined process invariants
hold, a supported verdict equals the verdict on the whole log.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache

from ..core import sql as controls
from ..core.graph import ACCEPT, ACT, CODES, CREATE, LIFE, catalog, identifier
from ..logic import checks, invariants, semantics, tiers
from ..logic.assumptions import (
    ACCEPT_SCOPED,
    COMPLETE,
    LINKED,
    OFFER,
    OPEN_OFFERS,
    TERMINALS,
    UNK,
    VERDICTS,
    activities,
    atom,
    kind,
    required,
    subject,
)

CAP = 3  # how many broken invariants of one kind still add information
# A pattern that reads an absence means nothing when that type is hidden.
ABSENCE = {"P-R12-ABORT": semantics.CALL, "P-R20-STAFF": semantics.SUBMITTED}


@dataclass(frozen=True)
class Observation:
    """One view and the types the policy withholds from it. No model, no labels."""

    rows: Sequence[Mapping]
    hidden: frozenset
    sql: Mapping
    profile: invariants.Profile
    complete: frozenset  # types with a complete event in view
    refuted: frozenset  # facts the fixed integrity checks contradict
    tested: frozenset


@dataclass(frozen=True)
class Finding:
    rule: str
    verdict: str
    tier: str
    hidden: frozenset
    doubted: frozenset
    open: frozenset  # needed, neither tested nor contradicted
    clues: tuple  # broken invariants per kind, capped
    doubts: int  # contradicted facts anywhere in the view
    in_sight: bool = True  # the policy withholds no type the rule reads

    @property
    def supported(self) -> bool:
        return self.tier in tiers.CONCLUDING


@lru_cache(maxsize=512)
def restrict(model: invariants.Model, hidden: frozenset) -> invariants.Model:
    """Invariants that a sound log still meets after the hidden types are removed.

    A viewer keeps their own events of a hidden type, so such a type can be partly seen.
    """
    if not hidden:
        return model
    return replace(
        model,
        cooc=frozenset(p for p in model.cooc if p[1] not in hidden),
        order=frozenset(p for p in model.order if p[0] not in hidden),
        terminal=frozenset(p for p in model.terminal if p[0] not in hidden),
        offer=frozenset(p for p in model.offer if p[1] not in hidden),
        offer_cover=frozenset(p for p in model.offer_cover if hidden.isdisjoint(p[1])),
        signs=frozenset(p for p in model.signs if p[2] or p[1] not in hidden),
        cover=frozenset(p for p in model.cover if hidden.isdisjoint(p[1])),
    )


def _integrity(rows, hidden):
    refuted, tested = checks.integrity(rows)
    if CREATE not in hidden:
        return refuted, tested
    # The creation may be hidden, so an unmatched offer link is no error of the log.
    made = {identifier(r.get("EventID")) for r in rows if r[ACT] == CREATE} | {None}
    matched = [
        r
        for r in rows
        if not r[ACT].startswith("O_") or r[ACT] == CREATE or identifier(r.get("OfferID")) in made
    ]
    other = {a for a in refuted if kind(a) != LINKED and a != atom(COMPLETE, CREATE)}
    return checks.integrity(matched)[0] | other, tested


def observe(rows: Sequence[Mapping], hidden: frozenset = frozenset()) -> Observation:
    """`hidden` comes from the policy, never from the case."""
    refuted, tested = _integrity(rows, hidden)
    return Observation(
        rows,
        hidden,
        # The control calls an empty log inactive. An empty view supports nothing.
        controls.sql(rows, True) if rows else dict.fromkeys(CODES, UNK),
        invariants.profile(rows),
        frozenset(r[ACT] for r in rows if str(r.get(LIFE) or "").lower() == "complete"),
        frozenset(refuted),
        tested,
    )


def _evidence(seen, model):
    broken, passed, fired = invariants.assess(restrict(model, seen.hidden), seen.profile)
    if CREATE in seen.hidden:
        # Offers may be out of sight, so a check over all offers proves nothing.
        passed = {a for a in passed if kind(a) != COMPLETE or not subject(a).startswith("O_")}
    return seen.refuted | broken, seen.tested | passed, fired


def doubts(seen: Observation, model: invariants.Model) -> frozenset:
    """Facts the visible events contradict."""
    return frozenset(_evidence(seen, model)[0])


def _withheld(seen, model):
    """Completeness facts the policy takes away, unless the process rules the event out."""
    if not seen.hidden:
        return frozenset()
    p = seen.profile
    excluded = invariants._demands(model, p)[1]
    whole = {y for y in seen.hidden if y in model.single and p.counts[y] == 1}
    out = {atom(COMPLETE, y) for y in seen.hidden - excluded - whole}
    return frozenset(out | ({atom(COMPLETE, OFFER)} if CREATE in seen.hidden else set()))


def _unsaid(code, withheld):
    """Needs v8.8 leaves out. A policy can hide exactly the event that makes the control
    abstain (a second acceptance, an unfinished event of a forbidden pair) or that closes
    an offer before the case is cancelled."""
    if code in ACCEPT_SCOPED:
        types = {ACCEPT}
    elif code in OPEN_OFFERS:
        types = set(TERMINALS)
    elif code == "R10":
        types = {catalog()[code].a, catalog()[code].b}
    else:
        return frozenset()
    return withheld & {atom(COMPLETE, a) for a in types}


def _any_verdict(code, complete):
    """Without a verdict: every fact that some verdict of this rule would need."""
    return frozenset().union(*(required(code, v, complete) for v in VERDICTS))


def judge(seen: Observation, model: invariants.Model) -> dict[str, Finding]:
    """One finding per rule."""
    doubted, tested, fired = _evidence(seen, model)
    withheld = _withheld(seen, model)
    refuted = frozenset(doubted | withheld)
    present = seen.profile.acts

    def evidence(bad):
        return tiers.Evidence(present, seen.complete, frozenset(bad), frozenset(tested - refuted))

    every, by_right, by_log = evidence(refuted), evidence(withheld), evidence(doubted)
    count = Counter(f[0] for f in fired)
    clues = tuple(min(count[k], CAP) for k in invariants.KINDS)
    out = {}
    for code in CODES:
        extra = _unsaid(code, withheld) | {
            a
            for a in semantics.patterns(code, seen.sql[code], seen.rows)
            if ABSENCE.get(subject(a)) not in seen.hidden
        }
        v = tiers.classify(code, seen.sql[code], None, every, extra)
        need = v.assumptions or _any_verdict(code, seen.complete)
        out[code] = Finding(
            code,
            v.verdict,
            v.tier,
            frozenset(a for a in need if by_right.is_refuted(a)),
            frozenset(a for a in need if by_log.is_refuted(a)),
            frozenset(a for a in need if not every.is_refuted(a) and not every.is_tested(a)),
            clues,
            min(len(doubted), 8),
            seen.hidden.isdisjoint(activities(code)),
        )
    return out
