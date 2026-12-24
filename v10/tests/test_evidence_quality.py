"""Faults in the records of a case: mixed cases, equal times, odd numbers, one paper for two duties."""

import itertools

import pytest

from v10 import actions, desk, intake, lawcheck, rules, scope
from v10.store import Answers
from v10.tests.test_actions import BOOK, MODEL, SENT, changed, loan
from v10.tests.test_objects_and_time import CHECK, NO_TIME, RULE, accepted, made, sent
from v90.base import rights, service
from v90.core.graph import CASE, CREATE, LIFE
from v90.tests.conftest import flat_gate

LIMIT = "total amount of credit less than EUR 200 or more than EUR 75 000"
FIRST = RULE._replace(every=False)
AUDIT = rights.Access("sim", rights.AUDITOR, rights.AUDIT, None)


@pytest.fixture
def d(policy, known):
    return desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [CHECK], {})


# H1, D1: whose case is this?

MIXED = {
    "another case": {CASE: "Application_2"},
    "no case": {CASE: None},
    "another source": {"source": "b"},
    "another version": {"version": "2"},
}


def _mixed(name):
    return [{"source": "a", "version": "1", **r} for r in changed(**{SENT: MIXED[name]})]


@pytest.mark.parametrize("name", MIXED)
def test_mixed_records_are_set_aside_on_every_way_in(d, name):
    with pytest.raises(intake.Quarantined):
        desk.work(d, _mixed(name), AUDIT, ["R07"], {}, ())


def test_records_that_say_the_same_source_go_through(d):
    rows = [{"source": "a", "version": "1", **r} for r in loan()]
    assert [s.kind for s in desk.work(d, rows, AUDIT, ["R07"], {}, ())] == [actions.PROOF]


def test_only_an_auditor_hears_that_a_case_is_set_aside(d, tmp_path):
    handler = next(iter(d.policy.people))
    policy = rights.approve(
        rights.Policy(d.policy.roles, d.policy.people, d.policy.vocabulary, frozenset({"sim"}))
    )
    ledger, answers = (service.Ledger(tmp_path / "a.jsonl"), Answers(tmp_path / "b.json", BOOK, "x"))
    foreign = changed(**{SENT: {CASE: "Application_2", rights.RESOURCE: handler}})

    def said(person, purpose, case):
        cases = {"good": loan(), "bad": foreign}
        return desk.ask(d._replace(policy=policy), cases, ledger, answers, person, purpose, case, "R07")

    assert said("sim", rights.AUDIT, "bad")[0].startswith("Hồ sơ này đang được cách ly")
    assert said(handler, rights.HANDLE, "bad") == [service.REFUSED]
    assert said("x", rights.AUDIT, "bad") == said("x", rights.AUDIT, "none") == [service.REFUSED]


def test_a_fault_in_one_record_leaves_the_other_checks_alone(d):
    rows = changed(A_Pending={"time:timestamp": None})
    assert intake.refusal(rows) is None and {f.what for f in intake.faults(rows)} == {intake.NO_TIME}
    assert [s.kind for s in desk.work(d, rows, AUDIT, ["R07"], {}, ())] == [actions.PROOF]


def test_each_fault_of_a_record_is_named():
    rows = [made("A"), made("A", 6), sent("B"), sent(None), accepted("A", OfferedAmount="inf")]
    rows += [made("C", **{LIFE: None}), accepted("C", EventID=None)]
    assert {f.what for f in intake.faults(rows)} == {
        intake.TWICE, intake.DANGLING, intake.NO_OFFER, intake.NOT_NUMBER, intake.NO_STATE, intake.NO_NAME,
    }  # fmt: skip


# H2: which one was first?


@pytest.mark.parametrize("last", [{}, NO_TIME], ids=["one instant", "one without time"])
def test_first_triggers_that_disagree_leave_it_open_and_are_named(d, last):
    check = CHECK._replace(rule=FIRST, control=None)
    both = [accepted("A", EventID="x"), accepted("B", EventID="y", **last)]
    logs = [[made("A"), made("B", 6), sent("A"), *p] for p in itertools.permutations(both)]
    assert {rules.verdict(FIRST, log) for log in logs} == {rules.UNK}
    steps = [desk.work(d._replace(checks=[check]), log, AUDIT, ["L"], {}, ()) for log in logs]
    assert steps[0] == steps[1] and steps[0][0].kind == actions.CHECK_TIME


def test_first_triggers_that_agree_settle_it():
    both = [accepted("A", EventID="x"), accepted("B", EventID="y")]
    good = [made("A"), made("B", 6), sent("A"), sent("B", 8)]
    assert rules.verdict(FIRST, good + both) == rules.YES
    assert rules.verdict(FIRST, good[:2] + both) == rules.NO
    assert rules.verdict(RULE, good[:3] + both) == rules.NO  # every trigger counts: B was never sent


# H3: the amount of each accepted offer.


@pytest.mark.parametrize(
    ("amount", "want"),
    [(199, scope.APPLIES), (200, scope.CLEAR), (75000, scope.CLEAR), (75001, scope.APPLIES)],
)
def test_both_ends_of_the_limit(amount, want):
    assert scope.state(LIMIT, [made("A", OfferedAmount=amount), accepted("A")]) == want


@pytest.mark.parametrize(
    "rows",
    [
        [made("A"), accepted("A"), accepted("B", EventID="x")],
        [made("A"), made("B", 6, OfferedAmount=90000), accepted("A"), accepted("B", EventID="x")],
        [made("A"), accepted("A", 9, **NO_TIME)],
        [made("A", **NO_TIME), accepted("A")],
        [made("A", OfferedAmount=True), accepted("A")],
        [made("A"), made("A", 6)],
    ],
    ids=["B not made", "two sides", "accepted when", "made when", "true", "twice, none accepted"],
)
def test_an_amount_nobody_can_be_sure_of_stays_open(rows):
    assert scope.state(LIMIT, rows) == scope.state(LIMIT, rows[::-1]) == scope.OPEN


# H4: what is a number?


@pytest.mark.parametrize("bad", [float("nan"), "nan", "-inf", True, "True", [1], b"5", ""])
def test_what_is_no_finite_number(bad):
    assert intake.number(bad) is None


def test_missing_zero_and_malformed_are_three_things(d):
    r = RULE._replace(field="CreditScore", needed=((CREATE,),))
    said = {v: rules.verdict(r, [made("A", CreditScore=v), accepted("A")]) for v in (None, 0, -1, "700")}
    assert said == {None: rules.UNK, 0: rules.NO, -1: rules.NO, "700": rules.YES}
    assert rules.verdict(r._replace(blank=True), [made("A", CreditScore=0), accepted("A")]) == rules.UNK
    check = lawcheck.Check(r, "Art8(1)", None, {}, "")
    rows = [made("A", CreditScore="inf"), accepted("A")]
    (step,) = desk.work(d._replace(checks=[check]), rows, AUDIT, ["L"], {}, ())
    assert step.kind == actions.CHECK_RECORD and "CreditScore không phải là một số" in step.why


# H5: one paper, several things to find in it.


def _two(order):
    made_ = {
        n: CHECK._replace(control=None, claims=(c,), rule=RULE._replace(id=n))
        for n, c in (("rA", "Alpha"), ("rB", "Beta"))
    }
    return [made_[n] for n in order]


def test_a_shared_paper_lists_every_claim_and_each_is_closed_by_itself(d):
    def work(order, held=()):
        return desk.work(d._replace(checks=_two(order)), loan(), AUDIT, list(order), {}, held)

    (one,), (other,) = work(("rA", "rB")), work(("rB", "rA"))
    assert one == other and "[rA]" in one.why and "Alpha" in one.why and "Beta" in one.why
    (left,) = work(("rA", "rB"), held=["rA"])
    assert left.rules == ("rB",) and "Beta" in left.why and "Alpha" not in left.why
    assert work(("rA", "rB"), held=["rA", "rB"]) == []
