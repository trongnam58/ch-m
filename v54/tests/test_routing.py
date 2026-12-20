import pytest

from v5.graph import ACCEPT, CREATE, LIFE, ONLINE, SENT, TIME
from v5.tests.test_loop import event
from v53.policy import assess
from v54.routing import route


def test_missing_trace_is_not_a_confirmed_or_priority_flag():
    d, w, b = route([])
    assert d == assess([])["decisions"]
    assert not w and not b


def test_absence_does_not_trigger_positive_alert():
    _, work, _ = route([event("A_Denied", "d", 1), event("A_Cancelled", "z", 2)])
    assert not {"R02", "R10"}.intersection(work)


@pytest.mark.parametrize(
    "x,flag", [(0, True), (None, False), ("0", False), (False, False), (10, False)]
)
def test_incomplete_or_default_amount(x, flag):
    data = [event("A_Create Application", "e", 1, **{"case:RequestedAmount": x})]
    verdict, work, _ = route(data)
    assert bool(work.get("R20", {}).get("priority")) is flag
    assert verdict["R20"] != "VIOLATION"


def test_lost_trigger_never_interpreted_as_amount_zero():
    verdict, work, _ = route(
        [event("A_Concept", "e", 2, **{"case:RequestedAmount": 0})]
    )
    assert verdict["R20"] == "UNKNOWN"
    assert not work["R20"]["priority"]


def test_disagreement_about_amount_is_not_consistent():
    data = [
        event("A_Create Application", "e", 1, **{"case:RequestedAmount": 0}),
        event("A_Concept", "f", 2, **{"case:RequestedAmount": 120}),
    ]
    assert not route(data)[1]["R20"]["priority"]


def test_online_is_context_not_a_positive_verdict():
    rows = [event(CREATE, "offer", 1), event(ONLINE, "s", 2, "offer")]
    d, w, _ = route(rows)
    assert w["R09"]["priority"] and d["R09"] == "UNKNOWN"
    assert w["R09"]["tasks"][0]["context"] == [("online_only", 2)]
    rows.append(event(CREATE, "other", 3))
    assert not route(rows)[1]["R09"]["priority"]


def test_cases_with_no_matching_offer_do_not_borrow_other_evidence():
    data = [
        event(CREATE, "a", 1),
        event(CREATE, "b", 2),
        event(ONLINE, "s", 3, "a"),
        event(ACCEPT, "z", 4, "b"),
    ]
    assert not route(data)[1]["R07"]["priority"]


@pytest.mark.parametrize("day,priority", [(16, False), (17, True)])
def test_window_boundary_precedence(day, priority):
    rows = [
        event(CREATE, "a", 1),
        event(SENT, "s", 2, "a"),
        event("A_Cancelled", "c", day),
    ]
    verdict, work, _ = route(rows)
    assert bool(work.get("R15", {}).get("priority")) is priority
    assert verdict["R15"] == ("UNKNOWN" if priority else "SATISFIED")


def test_unknown_clock_and_conflicting_id_never_prove_lateness():
    rows = [
        event(CREATE, "a", 1),
        event(SENT, "s", 2, "a"),
        event("A_Cancelled", "c", 19),
    ]
    for invalid in (
        [rows[0], rows[1] | {TIME: None}, rows[2]],
        rows + [rows[1] | {LIFE: "start"}],
    ):
        assert not route(invalid)[1].get("R15", {}).get("priority")


def test_one_abort_does_not_clear_two_validations():
    rows = [
        event("A_Validating", "v1", 1),
        event("W_Call after offers", "w", 2) | {LIFE: "ate_abort"},
        event("A_Validating", "v2", 3),
    ]
    d, w, _ = route(rows)
    assert d["R12"] == "UNKNOWN" and not w["R12"]["priority"]
    assert [a["context"] for a in w["R12"]["tasks"]] == [[], [("earlier_abort", 2)]]
    assert route([r | {"_position": 123} for r in reversed(rows)]) == (
        d,
        w,
        route(rows)[2],
    )
