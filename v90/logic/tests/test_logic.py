"""Assumptions, tiers, integrity checks and invariants. Synthetic rows only."""

import pandas as pd

from v90.core.graph import catalog
from v90.logic import checks, invariants, semantics, tiers
from v90.logic.assumptions import (
    NO,
    OFF,
    YES,
    atom,
    observational,
    required,
)

T0 = pd.Timestamp("2016-03-01 09:00", tz="UTC")


def ev(act, minutes, eid, offer=None, life="complete", **extra):
    row = {
        "concept:name": act,
        "time:timestamp": T0 + pd.Timedelta(minutes=minutes),
        "lifecycle:transition": life,
        "EventID": eid,
        "OfferID": offer,
        "case:ApplicationType": "New credit",
        "case:RequestedAmount": 10000.0,
    }
    row.update(extra)
    return row


def offer_case(sent=True, accepted=True):
    rows = [
        ev("A_Create Application", 0, "A1"),
        ev("A_Accepted", 5, "A2"),
        ev("O_Create Offer", 10, "Offer_1", MonthlyCost=200.0, OfferedAmount=10000.0,
           NumberOfTerms=60.0, CreditScore=700.0 if accepted else 0.0, Selected=accepted),
        ev("O_Created", 11, "O1", "Offer_1"),
    ]
    if sent:
        rows.append(ev("O_Sent (mail and online)", 12, "O2", "Offer_1"))
    if accepted:
        rows.append(ev("O_Accepted", 20, "O3", "Offer_1"))
    return rows


# Assumption calculus -------------------------------------------------------


def test_response_violation_needs_complete_target_only():
    need = required("R09", NO)  # Response O_Create Offer -> O_Sent, offer-scoped
    assert atom("complete", "O_Sent (mail and online)") in need
    assert atom("complete", "O_Create Offer") not in need
    assert atom("complete", "offer") not in need


def test_response_satisfied_needs_complete_activation_and_whole_offers():
    need = required("R09", YES)
    assert atom("complete", "O_Create Offer") in need
    assert atom("complete", "offer") in need
    assert atom("complete", "O_Sent (mail and online)") not in need


def test_negative_template_violation_is_certain_under_deletion():
    assert not {a for a in required("R02", NO) if a.startswith("complete:")}
    assert {atom("complete", "A_Denied"), atom("complete", "A_Pending")} <= required("R02", YES)


def test_chain_satisfied_needs_every_activity():
    assert atom("complete", "*") in required("R03", YES)
    assert atom("complete", "*") not in required("R03", NO)


def test_not_coexistence_depends_on_present_activity():
    need = required("R10", YES, present={"A_Cancelled"})
    assert atom("complete", "A_Pending") in need
    assert atom("complete", "A_Cancelled") not in need


def test_existence_r20_reads_absence_as_zero_only_for_violation():
    assert atom("complete", "A_Create Application") in required("R20", NO)
    assert atom("complete", "A_Create Application") not in required("R20", YES)
    assert atom("valued", "case:RequestedAmount") in required("R20", YES)


def test_guard_value_assumption_on_target():
    assert atom("valued", "O_Create Offer.CreditScore") in required("R17", NO)
    assert atom("linked", "O_Accepted") in required("R17", NO)


def test_observational_drops_closed_world_atoms():
    kept = observational(required("R05", YES))
    assert kept and not {a for a in kept if a.startswith("complete:")}


def test_every_rule_and_verdict_has_assumptions():
    for code in catalog():
        for verdict in (YES, NO, OFF):
            if code == "R20" and verdict == OFF:
                continue
            assert required(code, verdict), (code, verdict)


# Tiers ---------------------------------------------------------------------


def evidence(refuted=(), tested=(), present=("O_Create Offer",)):
    return tiers.Evidence(frozenset(present), frozenset(present), frozenset(refuted), frozenset(tested))


def test_proven_needing_untested_whole_offers_falls_to_conditional():
    v = tiers.classify("R09", YES, YES, evidence())
    assert v.tier == tiers.UNCHECKED and atom("complete", "offer") in v.open


def test_proven_without_structural_atom_stays_proven():
    v = tiers.classify("R01", YES, YES, evidence(present=("A_Concept", "A_Create Application")))
    assert v.tier == tiers.PROVEN


def test_refuted_atom_withholds_verdict():
    bad = atom("complete", "O_Sent (mail and online)")
    v = tiers.classify("R09", NO, None, evidence(refuted=[bad]))
    assert v.tier == tiers.REFUTED and v.conclusion == "UNKNOWN" and bad in v.refuted


def test_star_atom_refuted_by_any_activity():
    v = tiers.classify("R03", YES, None, evidence(refuted=[atom("complete", "W_Call after offers")]))
    assert v.tier == tiers.REFUTED


def test_all_atoms_tested_gives_checked():
    need = required("R02", NO)
    present = ("A_Denied", "A_Pending")
    v = tiers.classify("R02", NO, None, evidence(tested=need, present=present))
    assert v.tier == tiers.CHECKED and not v.open


def test_semantic_pattern_keeps_violation_open():
    extra = frozenset({atom("semantics", "P-R12-ABORT")})
    need = required("R12", NO)
    v = tiers.classify("R12", NO, None, evidence(tested=need, present=("A_Validating",)), extra)
    assert v.tier == tiers.UNCHECKED and v.open == extra




# Integrity checks and invariants -------------------------------------------


def test_integrity_flags_conflicting_duplicate_missing_time_and_broken_link():
    rows = offer_case()
    rows.append(dict(rows[3], **{"lifecycle:transition": "schedule"}))  # same EventID O1
    rows.append(ev("O_Cancelled", 30, "O9", "Offer_404"))
    rows.append(dict(ev("O_Returned", 25, "O8", "Offer_1"), **{"time:timestamp": None}))
    refuted, _ = checks.integrity(rows)
    assert atom("unique", "O_Created") in refuted
    assert atom("timed", "O_Returned") in refuted
    assert {atom("linked", "O_Cancelled"), atom("complete", "O_Create Offer")} <= refuted


def test_integrity_flags_inconsistent_case_attribute():
    rows = offer_case()
    rows[1] = dict(rows[1], **{"case:RequestedAmount": 10001.0})
    refuted, _ = checks.integrity(rows)
    assert atom("valued", "case:RequestedAmount") in refuted


def _model(n=8):
    return invariants.mine(invariants.profile(offer_case()) for _ in range(n))


def test_invariants_refute_missing_offer_event():
    model = _model()
    refuted, _, fired = invariants.assess(model, invariants.profile(offer_case(sent=False)))
    assert atom("complete", "O_Sent (mail and online)") in refuted
    assert any(f[0] in ("cooc", "offer") for f in fired)


def test_clean_view_passes_and_single_event_loss_is_guarded():
    model = _model()
    refuted, tested, fired = invariants.assess(model, invariants.profile(offer_case()))
    assert not refuted and not fired
    assert atom("complete", "O_Sent (mail and online)") in tested


def test_order_blame_goes_to_the_one_shifted_activity():
    model = _model()
    rows = offer_case()
    rows[3] = dict(rows[3], **{"time:timestamp": T0 - pd.Timedelta(days=1)})  # O_Created first
    refuted, _, _ = invariants.assess(model, invariants.profile(rows))
    assert atom("timed", "O_Created") in refuted
    assert atom("timed", "A_Create Application") not in refuted


def test_value_flip_is_blamed_on_the_value():
    model = _model()
    rows = offer_case()
    rows[2] = dict(rows[2], MonthlyCost=0.0)
    refuted, _, _ = invariants.assess(model, invariants.profile(rows))
    assert atom("valued", "O_Create Offer.MonthlyCost") in refuted
    assert atom("linked", "O_Accepted") not in refuted


# Semantics and applicability ------------------------------------------------


def test_semantic_patterns_only_qualify_violations():
    rows = offer_case() + [ev("W_Call after offers", 40, "W1", life="ate_abort")]
    assert semantics.patterns("R12", NO, rows) == {atom("semantics", "P-R12-ABORT")}
    assert not semantics.patterns("R12", YES, rows)


