"""The next step for one check: which kind, from what the person may see, and never twice."""

import copy

import pytest

from openlaw import questions
from v10 import absence, actions
from v90 import repair
from v90.base import rights
from v90.base.kg import READ, Knowledge
from v90.base.tests.conftest import event, loan
from v90.core.graph import ACT, CREATE, TIME
from v90.logic import invariants
from v90.tests.conftest import flat_gate

SENT, ONLINE = "O_Sent (mail and online)", "O_Sent (online only)"
BOOK = questions.load()
MODEL = invariants.mine([invariants.profile(loan())] * 6)
SEES_ALL, NOTHING_SURE = flat_gate(0.3), flat_gate(2.0)


def changed(**by_act):
    """The ordinary loan; an activity set to None is taken out, a mapping overwrites its fields."""
    out = []
    for r in loan():
        change = by_act.get(r[ACT], {})
        if change is not None:
            out.append({**r, **change})
    return out


def view(rows, known, gate=SEES_ALL, hidden=frozenset()):
    return actions.look(rows, hidden, known, MODEL, gate, BOOK)


@pytest.fixture
def step(policy, known):
    def first(rows, code="R07", gate=SEES_ALL, **more):
        return actions.steps(view(rows, known, gate), code, Knowledge(policy), BOOK, **more)

    return first


ONLINE_ONLY = {SENT: {ACT: ONLINE}}


# The nine situations of the R07 demo in research/iciit2027/handoff, on the real selector.


def test_an_offer_sent_online_only_is_one_question_of_policy(step):
    (only,) = step(changed(**ONLINE_ONLY))
    assert (only.kind, only.what) == (actions.ASK_POLICY, ("Q1",)) and only.why == BOOK["Q1"].ask


def test_the_channel_of_another_offer_changes_nothing(step):
    other = [event(90, CREATE, 4, "User_2", EventID="B"), event(91, ONLINE, 6, "User_2", "B")]
    rows = sorted([*changed(**ONLINE_ONLY), *other], key=lambda r: str(r[TIME]))
    assert [s.what for s in step(rows)] == [("Q1",)]


def test_a_right_order_leaves_a_control_of_v90_nothing_to_do(step):
    assert step(loan()) == []  # the document is asked for by the confirmed rule, see test_lawcheck.py


def test_a_send_that_is_nowhere_is_looked_up(step):
    first = step(changed(**{SENT: None}), gate=NOTHING_SURE)[0]
    assert (first.kind, first.what, first.offers) == (actions.FIND_RECORD, (SENT,), ("E4",))


def test_a_record_without_its_offer_has_its_link_checked(step):
    first = step(changed(O_Accepted={"OfferID": None}), gate=NOTHING_SURE)[0]
    assert (first.kind, first.what) == (actions.CHECK_LINK, ("O_Accepted",))


def test_no_trigger_is_not_a_violation(step):
    found = step(changed(O_Accepted=None, A_Pending=None))
    assert not any(s.kind == actions.CONFIRM for s in found)


def test_who_may_not_see_the_evidence_is_routed_whatever_is_hidden(policy, known):
    def routed(rows):
        access = rights.Access("", "poor", rights.HANDLE, frozenset({"A_Accepted"}))
        hidden = rights.hidden(access, policy.vocabulary | READ)
        seen = view(rights.view(rows, access), known, NOTHING_SURE, hidden)
        return [actions.steps(seen, c, Knowledge(policy), BOOK) for c in seen.levels]

    first = routed(loan())
    assert {s.kind for f in first for s in f} >= {actions.ROUTE}
    assert first == routed(changed(**ONLINE_ONLY)) == routed(changed(**{SENT: None, "O_Accepted": None}))


def test_the_role_a_case_is_passed_to_does_not_pass_it_on(small):
    policy = small.policy
    graph, vocabulary = Knowledge(policy), policy.vocabulary | READ
    dependencies = repair.mine([loan()] * 12)

    def seen(name):
        types = None if name == rights.AUDITOR else policy.roles.get(name, frozenset())
        access = rights.Access("", name, rights.HANDLE, types)
        hidden = rights.hidden(access, vocabulary)
        return view(rights.view(loan(), access), dependencies, NOTHING_SURE, hidden)

    for start in ("nobody", *policy.roles):
        for code in seen(start).levels:
            first = actions.steps(seen(start), code, graph, BOOK)[0]
            if first.kind == actions.ROUTE:
                assert actions.steps(seen(first.what[0]), code, graph, BOOK)[0].kind != actions.ROUTE


def test_a_doubt_left_by_the_settled_reading_is_not_called_done(step, monkeypatch):
    monkeypatch.setattr(actions, "_under", lambda *args: actions.UNK)
    assert step(changed(**ONLINE_ONLY), answers={"Q1": "có"})[0].kind == actions.CHECK_RECORD


def test_a_link_or_a_time_that_cannot_be_right_comes_before_any_conclusion(known):
    act = SENT
    unlinked, undated = (changed(**{act: {"OfferID": None}}), changed(**{act: {TIME: None}}))
    early = changed(**{act: {TIME: "2016-01-01T10:00:00+00:00"}})
    kinds = [
        [s.kind for s in actions.doubts(view(r, known), [act], "R07")] for r in (unlinked, undated, early)
    ]
    assert kinds == [[actions.CHECK_LINK], [actions.CHECK_TIME], [actions.CHECK_TIME]]
    assert actions.doubts(view(loan(), known), [act], "R07") == []


# Other faults of a record.


@pytest.mark.parametrize(
    ("change", "kind", "act"),
    [
        ({SENT: {TIME: None}}, actions.CHECK_TIME, SENT),
        ({SENT: {"lifecycle:transition": None}}, actions.CHECK_RECORD, SENT),
        ({CREATE: None}, actions.FIND_RECORD, CREATE),
    ],
)
def test_a_faulty_record_names_its_fault(step, change, kind, act):
    first = step(changed(**change), gate=NOTHING_SURE)[0]
    assert (first.kind, first.what) == (kind, (act,))


def test_two_copies_of_one_event_are_compared(step):
    twice = [*loan(), next(r for r in loan() if r[ACT] == SENT)]
    assert actions.CHECK_RECORD in [s.kind for s in step(twice, gate=NOTHING_SURE)]


def test_every_open_check_gets_a_step(policy, known):
    for rows in (loan(), changed(**{SENT: None}), changed(O_Accepted=None)):
        seen = view(rows, known, NOTHING_SURE)
        for code in seen.levels:
            assert actions.steps(seen, code, Knowledge(policy), BOOK), code


def test_an_answered_question_is_not_asked_again(step):
    rows = changed(**ONLINE_ONLY)
    assert step(rows, answers={"Q1": "có"}) == []  # online counts: the duty is met
    assert [s.kind for s in step(rows, answers={"Q1": "không"})] == [actions.CONFIRM]


def test_the_case_given_is_not_changed(step):
    rows = changed(**ONLINE_ONLY)
    before = copy.deepcopy(rows)
    step(rows)
    assert rows == before


def test_one_look_up_serves_every_rule_that_needs_it():
    a = actions.Step(actions.FIND_RECORD, (SENT,), ("a",), ("R07",))
    b = actions.Step(actions.CHECK_TIME, (SENT,), ("b",), ("R09",))
    c = actions.Step(actions.ROUTE, (SENT,), (), ("R01",))
    first, second = actions.merged([a, b, c])
    assert (first.rules, first.offers) == (("R07", "R09"), ("a", "b")) and second.kind == actions.ROUTE


# Why a step has no record.


def test_the_partner_of_a_lost_record_gives_it_away(known):
    lost = changed(A_Pending=None)
    assert absence.explain(lost, ["A_Pending"], None, known) == absence.LOST
    assert absence.explain(loan(), ["A_Pending"], None, known) is None


def test_without_any_trace_nothing_is_claimed(known):
    neither = changed(A_Pending=None, O_Accepted=None)
    assert absence.explain(neither, ["A_Pending"], None, known) == absence.QUIET
    assert absence.explain(loan(), ["A_Denied"], None, known) == absence.UNKNOWN
