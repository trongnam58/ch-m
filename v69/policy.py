"""Recover benchmark predictions at their natural case scope, with explicit limits."""
from dataclasses import dataclass

from v5.graph import (ACT, CREATE, CREATED, SENT, PENDING, TERMINAL, catalog)
from v66.bounds import Projection, POS, NEG, GAP, YES, NO
from v68.evidence import Support
from v68.policy import classify as baseline
from .proofs import certificate


def timely_witnesses(t, r):
    """A predecessor is not a consumable token in plain case precedence.

    Require a visible return between the dispatch and outcome as corroboration.
    A path need not refer to the same individual offer.
    """
    if not t.by[r.b]:
        return Support(reason="no_observed_trigger")
    paths = []
    for b in t.by[r.b]:
        choices = ((a, mid, b) for a in t.by[r.a] for mid in t.by["O_Returned"]
                   if t.before(a, b, r.days) == YES
                   and t.before(a, mid) == YES and t.before(mid, b) == YES)
        # Prefer the most recent recorded dispatch. Its identity is immaterial.
        path = max(choices, key=lambda p: (t.times[p[0]], t.times[p[1]]), default=None)
        if path is None:
            return Support(reason="missing_timed_path")
        paths.append(path)
    return Support(POS, "corroborated_case_precedence", tuple(paths))


def source_break(t, r):
    """Predict a record-level defect only with corroborating chain evidence.

    The missing origin alone never proves that no offer was created. An observed
    break in a related 'Chain Precedence' can itself be due to omissions.
    """
    registration = next((x.b for x in catalog().values()
                         if x.a == r.a and x.template == "Chain Precedence"), None)
    if registration != CREATED:
        return Support(reason="no_chain_control")
    for p in t.by[r.b]:
        if any(t.before(c, p) != NO for c in t.by[r.a]):
            continue
        for d in t.by[registration]:
            prior = [i for i, row in enumerate(t.rows) if row[ACT] != r.a
                     and t.before(i, d, adjacent=True) == YES]
            if len(prior) != 1:
                continue
            for s in t.by[SENT]:
                if t.before(d, s) == t.before(s, p) == YES:
                    return Support(NEG, "recorded_chain_break", ((prior[0], d, s, p),))
    return Support(reason="no_corroborating_break")


def fallback(t, r):
    # Operate on anonymous case projections only. Never override an explicit ID.
    if not r or r.template != "Precedence" or any(
            e.get("OfferID") is not None or e.get("EventID") is not None for e in t.rows):
        return Support(reason="out_of_scope")
    if r.a == SENT and r.b in TERMINAL and r.days and not r.guard:
        return timely_witnesses(t, r)
    if r.a == CREATE and r.b == PENDING and r.guard:
        return source_break(t, r)
    return Support(reason="no_case_pattern")


@dataclass(frozen=True)
class Assessment:
    prediction: str
    basis: Support
    strict: Support
    fixed: Support
    existential: Support


def classify(events, code, text=""):
    t = Projection(events)
    rule = catalog().get(code)
    old = baseline(events, code, text)
    basis = Support(old.prediction, "unchanged")
    if old.prediction == GAP and rule is not None:
        basis = fallback(t, rule)
    return Assessment(basis.label, basis, certificate(t, rule),
                      certificate(t, rule, fixed_case=True),
                      certificate(t, rule, catalog_cost=True))
