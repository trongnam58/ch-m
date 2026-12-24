"""The order of requests, by hand-made duties first and then through the checks of a real desk."""

import pytest

from v10 import actions, choose, desk, fields, lawcheck
from v10.choose import Content, Costs, Duty, Unit
from v10.tests.test_actions import BOOK, MODEL, SENT
from v10.tests.test_lawcheck import DOCUMENT
from v10.tests.test_objects_and_time import CHECK, NO_TIME, accepted, made, sent
from v90.base import rights
from v90.base.tests.conftest import loan
from v90.core.graph import key
from v90.tests.conftest import flat_gate

ALL = rights.Access("", rights.AUDITOR, rights.HANDLE, None)
FREE = Costs(content=0.0001)


def paper(name, claim="x", case="1", kind=actions.PROOF, offer=""):
    return Content(case, "v1", kind, name, offer, claim)


def duty(code, *needs, case="1", barred=None):
    return Duty(Unit(case, code, "", "r1"), tuple(frozenset((n,)) for n in needs), barred or {})


def first(open_, costs=Costs(), **how):  # noqa: B008
    return choose.ranked(choose.requests(open_, costs, **how))[0]


FIVE = [duty(f"D{i}", paper("hợp đồng", f"mục {i}")) for i in range(5)]
ONE = duty("Z", paper("biên bản"))


def test_the_paper_that_serves_five_duties_comes_before_the_one_for_one():
    best = first([ONE, *FIVE], costs=choose.costs({"content": 1}))
    assert best.step.what == ("hợp đồng",) and len(best.closes) == 5 and best.cost == 6
    # The same cost for both: opening five contents costs what opening one does.
    level = choose.costs({"open": {"PROOF": 1}, "content": 1e-9})
    assert first([ONE, *FIVE], level).step.what == ("hợp đồng",)


def priced(*pairs):
    """One request of each kind, with this gain and this cost."""
    kinds = (actions.PROOF, actions.CONFIRM, actions.CHECK_RECORD)
    weights = {f"K{i}": gain for i, (gain, _) in enumerate(pairs)}
    opening = {k: cost - 0.5 for k, (_, cost) in zip(kinds, pairs, strict=True)}
    costs = choose.costs({"open": opening, "content": 0.5, "weights": weights})
    return [duty(f"K{i}", paper(f"việc {i}", kind=k)) for i, k in enumerate(kinds)], costs


def test_gain_for_cost_decides_and_an_action_without_rights_is_never_ranked():
    open_, costs = priced((5, 10), (3, 2), (100, 5))
    order = [a.step.what[0] for a in choose.ranked(choose.requests(open_, costs))]
    assert order == ["việc 2", "việc 1", "việc 0"]
    shut = open_[2]._replace(barred=dict.fromkeys(open_[2].ready, choose.RIGHTS))
    left = choose.requests([*open_[:2], shut], costs)
    assert first([*open_[:2], shut], costs).step.what == ("việc 1",) and len(left) == 2
    open_, dear = priced((5, 1), (3, 2), (100, 500))
    assert [a.step.what[0] for a in choose.ranked(choose.requests(open_, dear))] == [
        "việc 0",
        "việc 1",
        "việc 2",
    ]


def test_a_tie_is_settled_the_same_way_in_any_order():
    open_ = [duty("A", paper("b")), duty("B", paper("a")), duty("C", paper("c"))]
    assert first(open_).step.what == first(open_[::-1]).step.what == ("a",)


def test_a_duty_that_appears_twice_counts_once():
    assert len(first([ONE, ONE]).closes) == 1


def test_when_nothing_closes_what_clears_most_opens_the_way():
    a, b, c = paper("x", "1"), paper("x", "2"), paper("y")
    open_ = [duty("A", a, c), duty("B", b, paper("z"))]
    best = first(open_, FREE)
    assert best.step.what == ("x",) and best.closes == () and best.clears == 2 and best.gain == 0
    assert "chưa khép được" in choose.why(best)


def test_what_is_not_due_yet_is_not_offered_and_the_duty_is_not_counted_as_closed():
    record, later = paper("bản ghi", kind=actions.CHECK_TIME), paper("hợp đồng")
    found = choose.requests([duty("A", record, later, barred={later: choose.PREREQUISITE})])
    assert [a.step.kind for a in found] == [actions.CHECK_TIME] and found[0].closes == ()


def test_opening_is_paid_once_and_each_content_is_paid_for():
    costs = choose.costs({"open": {"PROOF": 4}, "content": 2})
    assert first(FIVE, costs).cost == 4 + 5 * 2
    same = [duty("A", paper("p")), duty("B", paper("p"))]
    assert first(same, costs).cost == 6
    moved = duty("A", paper("role", kind=actions.ROUTE))
    assert first([moved], choose.costs({"transfer": 7})).cost == 1 + 1 + 7


@pytest.mark.parametrize("odd", [
    {"content": 0}, {"content": -1}, {"transfer": "1"}, {"content": True}, {"open": {"PROOF": float("nan")}},
    {"open": {"nothing": 1}}, {"minutes": 3}, {"weights": {"R07": 0}},
    [1], 3, {"open": []}, {"open": None}, {"weights": 2},
])  # fmt: skip
def test_a_cost_that_is_no_positive_number_is_refused(odd):
    with pytest.raises(ValueError):
        choose.costs(odd)


def question(version="v1", case=""):
    return Content(case, version, actions.ASK_POLICY, "Q1", "", "?")


def test_119_loans_wait_for_one_question_and_another_version_is_another_question():
    open_ = [duty("R07", question(), case=str(i)) for i in range(119)]
    found = choose.requests(open_)
    assert len(found) == 1 and len(found[0].closes) == 119 and found[0].cost == 2
    mixed = [*open_[:100], *(duty("R07", question("v2"), case=str(i)) for i in range(100, 119))]
    assert sorted(len(a.closes) for a in choose.requests(mixed)) == [19, 100]
    assert len(choose.requests(open_, share=False)) == 119


def test_without_joining_each_duty_makes_its_own_request():
    assert len(choose.requests(FIVE, merge=False)) == 5


def test_papers_of_two_loans_are_never_one_request():
    open_ = [duty("A", paper("hợp đồng", case=c), case=c) for c in "12"]
    assert len(choose.requests(open_)) == 2


# --- from the checks ------------------------------------------------------------------------


@pytest.fixture
def d(policy, known):
    return desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [CHECK], {})


def found(d, rows, access=ALL, known=choose.Known(), codes=("R07",)):  # noqa: B008
    return choose.duties(d, "1", rows, access, known, codes)


def test_each_offer_is_a_duty_of_its_own_and_one_paper_does_not_serve_the_other(d):
    rows = [made("A"), sent("A"), accepted("A"), made("B", 6), sent("B", 8), accepted("B", 10)]
    open_ = found(d, rows)
    assert [u.unit.offer for u in open_] == ["A", "B"]
    a = next(iter(open_[0].ready))
    left = found(d, rows, known=choose.Known(proven={a: "YES"}))
    assert [u.unit.offer for u in left] == ["B"]


def test_an_empty_number_as_the_log_reader_gives_it_does_not_break_the_choice(d):
    rows = [made("A", CreditScore=float("nan")), sent("A", 7, **NO_TIME), accepted("A")]
    assert found(d, rows) == found(d, [dict(r) for r in rows]) != []


def test_a_paper_waits_for_the_records_it_leans_on(d):
    open_ = found(d, [made("A"), sent("A", 7, **NO_TIME), accepted("A")])
    kinds = {a.step.kind for a in choose.requests(open_)}
    assert kinds == {actions.CHECK_TIME}
    assert actions.PROOF in {c.kind for u in open_ for c in u.barred}


def test_every_step_is_a_candidate_and_the_old_choice_still_shows_the_first(d):
    rows = [made("A"), sent("A", 7, **NO_TIME), accepted("A", 9, **NO_TIME)]
    new = {a.step.what[0] for a in choose.requests(found(d, rows))}
    old = desk.work(d, rows, ALL, ["R07"], {}, ())
    assert len(old) == 1 and len(new) == 2 and old[0].what[0] in new


def test_either_channel_is_enough_so_both_are_one_condition(d):
    own = d._replace(checks=[CHECK._replace(control=None)])
    open_ = found(own, [made("A"), accepted("A")], codes=("L",))
    assert any(len(n) == 2 and {c.kind for c in n} == {actions.FIND_RECORD} for n in open_[0].needs)
    assert not any(c.kind == actions.CONFIRM for n in open_[0].needs for c in n)


def test_a_change_of_the_records_makes_the_comparison_due_again(d):
    rows = [made("A"), made("B"), sent("B"), accepted("A")]
    one = next(iter(found(d, rows)[0].ready))
    assert one.kind == actions.CONFIRM
    known = choose.Known(proven={one: "NO"})
    assert found(d, rows, known=known) == []
    assert found(d, [made("A"), made("B"), sent("B", 8), accepted("A")], known=known)


def test_a_rule_of_another_version_does_not_take_over_what_a_paper_showed(d):
    rows = [made("A"), sent("A"), accepted("A")]
    seen = choose.Known(proven={next(iter(found(d, rows)[0].ready)): "YES"})
    assert found(d, rows, known=seen) == []
    other = d._replace(checks=[CHECK._replace(rule=CHECK.rule._replace(ties=True))])
    assert found(other, rows, known=seen)


def test_a_masked_check_gives_the_same_requests_whatever_the_field_holds(d, policy):
    grants = fields.approve(fields.propose(policy))
    grants = grants._replace(rows=frozenset(r for r in grants.rows if r[2] != "CreditScore"))
    shut = d._replace(grants=fields.approve(grants), checks=[])
    who = rights.decide(policy, "User_2", rights.HANDLE, loan())
    codes = desk.names(shut)
    seen = []
    for score in (900.0, 0.0, None, "abc"):
        rows = [r | {"CreditScore": score} if "CreditScore" in r else r for r in loan()]
        seen.append(repr(choose.ranked(choose.requests(choose.duties(shut, "1", rows, who, codes=codes)))))
    assert len(set(seen)) == 1 and "R17" in seen[0]


@pytest.mark.parametrize("whole", [True, False])
def test_the_version_of_the_source_does_not_show_in_the_order(d, policy, whole):
    """The version is a digest of the whole file, so also of what this person may not see."""
    who = ALL if whole else rights.decide(policy, "User_2", rights.HANDLE, loan())
    seen = set()
    for version in range(12):
        rows = [r | {"source": "bank", "version": key(version)} for r in [*loan(), sent("Z", 9, **NO_TIME)]]
        found = choose.requests(choose.duties(d, "1", rows, who, codes=desk.names(d)))
        for order in (choose.ranked(found), choose.most_duties(found)):
            seen.add((order[0].score, *(desk.say(a.step) + choose.why(a) for a in order)))
    assert len(seen) <= 2  # one for each way


def test_sending_a_loan_on_closes_nothing(d, policy):
    who = rights.Access("", "r", rights.HANDLE, policy.vocabulary - {SENT})
    best = first(found(d, [made("A"), accepted("A")], who))
    assert best.step.kind == actions.ROUTE and best.closes == () and best.clears == 1


def test_the_source_and_the_law_are_part_of_a_shared_question(d):
    waits = d._replace(checks=[lawcheck.with_questions(CHECK, ())])
    rows = [made("A"), {**sent("A"), "concept:name": "O_Sent (online only)"}, accepted("A")]

    def names(source, law):
        mine = [r | {"source": source} for r in rows]
        return {
            a.request for a in choose.requests(choose.duties(waits, "1", mine, ALL, codes=("R07",), law=law))
        }

    assert names("x", "1") == names("x", "1")
    assert len({*names("x", "1"), *names("y", "1"), *names("x", "2")}) == 3
    assert DOCUMENT


def test_a_comparison_is_not_offered_while_the_period_still_runs(d):
    """A deadline is looked at before anything is scored, like a right or a step that has to come first."""
    rule = CHECK.rule._replace(
        id="L", op="after", trigger=("O_Accepted",), needed=(("Never",),), within=(14, "day"), open_end=True
    )
    open_ = found(
        d._replace(checks=[CHECK._replace(control=None, rule=rule)]), [made("A"), accepted("A")], codes=("L",)
    )
    assert choose.RUNNING in {why for u in open_ for why in u.barred.values()}
    assert actions.CONFIRM not in {a.step.kind for a in choose.requests(open_)}


def test_different_questions_of_policy_are_not_joined_into_one():
    """The 119 loans of the old dev run met six questions: one request for each, never one for all."""
    open_ = [
        duty("R07", Content("", "v1", actions.ASK_POLICY, f"Q{i % 6}", "", "?"), case=str(i))
        for i in range(119)
    ]
    found = choose.requests(open_)
    assert len(found) == 6 and sorted(len(a.closes) for a in found) == [19, *[20] * 5]
