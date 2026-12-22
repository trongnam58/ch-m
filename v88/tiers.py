"""Three-tier verdicts from a proven decision, a closed-world verdict and evidence.

PROVEN       the v8.7 decision; needs only observation atoms, none refuted, and
             any structural closed-world atom it rests on must be tested
CONDITIONAL  the SQL verdict; CHECKED when every atom met a passing test,
             UNCHECKED when some atom is still open
REFUTED      an atom the verdict needs is contradicted; the verdict is withheld
UNKNOWN      no verdict to qualify
"""

from dataclasses import dataclass

from .assumptions import (
    ALL,
    BINARY,
    COMPLETE,
    LINKED,
    OFF,
    OFFER,
    TIMED,
    UNIQUE,
    UNK,
    VERDICTS,
    atom,
    kind,
    observational,
    required,
    subject,
)

PROVEN, CHECKED, UNCHECKED, REFUTED, UNKNOWN = (
    "PROVEN",
    "CONDITIONAL_CHECKED",
    "CONDITIONAL_UNCHECKED",
    "REFUTED",
    "UNKNOWN",
)
TIERS = (PROVEN, CHECKED, UNCHECKED, REFUTED, UNKNOWN)
CONCLUDING = frozenset((PROVEN, CHECKED, UNCHECKED))
VACUOUS = frozenset((TIMED, UNIQUE, LINKED))
# Closed-world atoms that a v8.7 proof silently relies on (found on F15).
STRUCTURAL = frozenset((atom(COMPLETE, OFFER),))


@dataclass(frozen=True)
class Evidence:
    present: frozenset  # activities with any event in view
    complete: frozenset  # activities with a complete event in view
    refuted: frozenset
    tested: frozenset

    def is_refuted(self, a):
        if subject(a) == ALL:
            return any(kind(r) == kind(a) for r in self.refuted)
        return a in self.refuted

    def is_tested(self, a):
        k, s = kind(a), subject(a)
        if s == ALL:
            if k == COMPLETE:
                return False
            return all(atom(k, x) in self.tested for x in self.present)
        if k in VACUOUS and s not in self.present:
            return True  # no such event, nothing to be wrong
        return a in self.tested


@dataclass(frozen=True)
class Verdict:
    rule: str
    verdict: str
    tier: str
    assumptions: frozenset
    refuted: frozenset
    open: frozenset

    @property
    def conclusion(self):
        return self.verdict if self.tier in CONCLUDING else UNK


def _qualify(code, verdict, need, evidence, tier):
    bad = frozenset(a for a in need if evidence.is_refuted(a))
    if bad:
        return Verdict(code, verdict, REFUTED, need, bad, frozenset())
    open_ = frozenset(a for a in need if not evidence.is_tested(a))
    if tier is None:
        tier = UNCHECKED if open_ else CHECKED
    return Verdict(code, verdict, tier, need, frozenset(), open_)


def classify(code, sql, proven, evidence, extra=frozenset()):
    if proven in BINARY:
        full = required(code, proven, evidence.complete)
        structural = full & STRUCTURAL
        # A proof may not rest on a structural closed-world atom nobody tested.
        if all(evidence.is_tested(a) for a in structural):
            need = observational(full) | structural
            return _qualify(code, proven, need, evidence, PROVEN)
    if sql in VERDICTS:
        need = required(code, sql, evidence.complete) | extra
        return _qualify(code, sql, need, evidence, None)
    return Verdict(code, UNK, UNKNOWN, frozenset(), frozenset(), frozenset())


def conclusions(verdicts, tiers):
    """Rule -> verdict when the tier is admitted, else UNKNOWN; INACTIVE kept."""
    return {
        k: v.verdict if v.tier in tiers and v.verdict in (*BINARY, OFF) else UNK
        for k, v in verdicts.items()
    }
