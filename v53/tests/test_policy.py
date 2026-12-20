"""Synthetic, no access to the official file or its labels."""

import pytest

from v5.graph import ACCEPT, CANCEL, CREATE, CREATED, LIFE, PENDING, SENT, TIME
from v5.tests.test_loop import event
from v52.controls import NO, OFF, UNK, YES
from v53.benchmark import workload
from v53.policy import FAMILY, assess
from v401 import CODES


def decision(rows, code):
    return assess(rows)["decisions"][code]


def offer(name="a", day=1, **fields):
    return event(CREATE, name, day, **fields)


def test_policy_is_exhaustive_and_empty_is_flagged():
    assert tuple(FAMILY) == CODES
    result = assess([])
    assert result["case_flags"] == ["empty_trace"]
    assert set(result["decisions"].values()) == {OFF}
    assert workload(result)["cases_to_review"] == 1
    assert result["legal_verdict"] is None


@pytest.mark.parametrize(
    "cost,want", [(0, NO), (-1, NO), (True, UNK), ("12", UNK), (None, UNK), (9.99, YES)]
)
def test_intrinsic_cost_does_not_need_a_clock(cost, want):
    row = offer(MonthlyCost=cost)
    row[TIME] = None
    rec = assess([row])
    assert rec["decisions"]["R21"] == want
    if want == YES:
        assert rec["details"]["R21"]["scope"] == "recorded_activations"
        assert rec["details"]["R21"]["strict_v52"] == UNK
    assert rec["legal_verdict"] is None


def test_costs_cover_each_recorded_offer_with_conflict_precedence():
    rows = [offer(MonthlyCost=5), offer("b", 2, MonthlyCost=0)]
    assert decision(rows, "R21") == NO
    rows[1]["MonthlyCost"] = None
    assert decision(rows, "R21") == UNK
    assert decision(rows + [offer("b", 3, MonthlyCost=1)], "R21") == "CONFLICT"
    assert decision([offer(MonthlyCost=10) | {"OfferID": "other"}], "R21") == "CONFLICT"


def test_existential_only_needs_one_positive_but_not_absence():
    good = event("A_Create Application", "app", 1, **{"case:RequestedAmount": 100})
    assert decision([good], "R20") == YES
    assert decision([good | {"case:RequestedAmount": 0}], "R20") == UNK
    assert decision([good | {LIFE: "schedule"}], "R20") == UNK


@pytest.mark.parametrize(
    "rule,rows",
    [
        ("R02", [event("A_Denied", "d", 1)]),
        ("R03", [offer(), event(ACCEPT, "a1", 2, "a"), event(PENDING, "p", 3)]),
        ("R04", [offer(), event(CREATED, "c", 2, "a")]),
        ("R06", [offer(), event(ACCEPT, "a1", 2, "a"), event(PENDING, "p", 3)]),
        ("R10", [event("A_Cancelled", "z", 3)]),
        ("R11", [offer(), event("A_Cancelled", "z", 3), event(CANCEL, "o", 4, "a")]),
        ("R22", [offer(), event("A_Cancelled", "z", 3), event(CANCEL, "o", 4, "a")]),
    ],
)
def test_no_positive_by_silence_or_incomplete_inventory(rule, rows):
    result = assess(rows)
    assert result["decisions"][rule] == UNK
    assert any(d["rule"] == rule for d in result["review"]["demands"])


@pytest.mark.parametrize("rule,first", [("R02", "A_Denied"), ("R10", "A_Cancelled")])
def test_forbidden_pair_is_explicit_counterexample(rule, first):
    rows = [event(first, "d", 1), event(PENDING, "p", 2)]
    assert decision(rows, rule) == NO
    assert assess(rows)["details"][rule]["scope"] == "explicit_counterexample"


def test_positive_and_missing_pairs_are_different():
    a = event("A_Create Application", "e", 1)
    b = event("A_Concept", "b", 2)
    assert decision([a, b], "R01") == YES
    assert decision([b], "R01") == UNK
    assert decision([a, b | {TIME: a[TIME]}], "R01") == UNK
    assert decision([a, offer("a", 3), event("A_Accepted", "ok", 2)], "R08") == YES
    assert (
        decision(
            [a | {"case:ApplicationType": "Limit raise"}, event("A_Accepted", "y", 2)],
            "R13",
        )
        == YES
    )


def test_contact_records_need_completion_before_validation():
    call = event("W_Call after offers", "w", 1)
    validation = event("A_Validating", "v", 2)
    assert decision([call, validation], "R12") == YES
    assert decision([call | {LIFE: "schedule"}, validation], "R12") == UNK
    assert decision([call | {TIME: None}, validation], "R12") == UNK
    assert decision([call | {TIME: validation[TIME]}, validation], "R12") == UNK


def test_deadlines_are_inclusive_and_do_not_use_date_of_next_event():
    sent = event(SENT, "s", 2, "a")
    rows = [offer(), sent]
    assert decision(rows + [event("A_Cancelled", "c", 16)], "R15") == YES
    assert decision(rows + [event("A_Cancelled", "c", 17)], "R15") == UNK
    assert decision(rows + [event(CANCEL, "x", 3, "a")], "R16") == YES
    late = event(CANCEL, "x", 3, "a") | {TIME: "2020-02-02T00:00:00Z"}
    assert decision(rows + [late], "R16") == UNK


def test_orphaned_child_cannot_hide_a_deleted_activation():
    rows = [offer(), event(SENT, "s", 3, "a"), event(CREATED, "other", 2, "deleted")]
    result = assess(rows)
    detail = result["details"]["R09"]
    assert detail["before_inventory_check"] == YES
    assert detail["reasons"] == ["orphan_offer"]
    assert result["decisions"]["R09"] == UNK
    assert detail["gap_event"] in result["event_index"]


@pytest.mark.parametrize(
    "code,events",
    [
        ("R05", [event(CREATED, "c", 3, "a"), event(SENT, "s", 4, "a")]),
        ("R07", [event(SENT, "s", 4, "a"), event(ACCEPT, "ac", 5, "a")]),
        ("R16", [event(SENT, "s", 4, "a"), event(CANCEL, "cc", 5, "a")]),
    ],
)
def test_unresolved_secondary_offer_requires_review(code, events):
    rows = [offer(), offer("b", 2), *events]
    rec = assess(rows)
    assert rec["details"][code]["before_inventory_check"] == YES
    assert rec["decisions"][code] == UNK
    assert rec["review"]["joint_cost"] <= rec["review"]["independent_cost"]


def test_direct_link_and_typed_guard_on_same_offer():
    rows = [offer(NumberOfTerms=12), event(SENT, "s", 4, "a")]
    assert decision(rows, "R18") == YES
    assert decision([offer(NumberOfTerms=0), rows[1]], "R18") == NO
    assert (
        decision(
            [
                offer(NumberOfTerms=12),
                offer("b", 2, NumberOfTerms=0),
                event(SENT, "s", 4, "b"),
            ],
            "R18",
        )
        == NO
    )
    assert decision([rows[0], rows[1] | {"OfferID": None}], "R18") == UNK


@pytest.mark.parametrize("k", ["R14", "R17", "R19"])
def test_accepted_offer_needs_unique_confirmation(k):
    rows = [
        offer(OfferedAmount=10, CreditScore=5, Selected=True),
        event(ACCEPT, "ac", 3, "a"),
        event(PENDING, "p", 4),
    ]
    assert decision(rows, k) == YES
    assert decision(rows + [offer("b", 2)], k) == UNK
    assert decision([rows[0], rows[1] | {"OfferID": "missing"}, rows[2]], k) != YES


def test_prediction_not_dependent_on_order_or_hidden_positions():
    rows = [offer(MonthlyCost=20), event(SENT, "s1", 3, "a")]
    result = assess(rows)
    assert result == assess(
        [r | {"_position": n + 80} for n, r in enumerate(reversed(rows))]
    )
    for detail in result["details"].values():
        assert all(
            uid in result["event_index"] for path in detail["citations"] for uid in path
        )
