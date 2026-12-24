"""A confirmed rule and its open readings, on the ordinary loan and its small variations."""

import pytest

from openlaw import questions
from v10 import actions, assume, lawcheck, rules
from v10.tests.test_actions import BOOK, ONLINE, ONLINE_ONLY, SENT, changed, view
from v90.base.kg import READ, Knowledge
from v90.base.tests.conftest import event, loan
from v90.core.graph import CREATE, TIME

DOCUMENT = "bản thông tin đã gửi"
R07 = rules.Rule("L", rules.BEFORE, ("O_Accepted",), ((SENT, ONLINE),), same_offer=True, gaps=("nội dung",))
NOT_ONLINE = next(v for v in assume.variants(R07) if v.choice == ONLINE)
WORK = rules.Rule("W", rules.BEFORE, ("O_Accepted",), (("W_Validate application",),), gaps=("x",))


def check(rule=R07, control="R07", left=None, **more):
    left = {"L.V1": NOT_ONLINE} if left is None else left
    return lawcheck.Check(rule, "Art5(1)", control, left, DOCUMENT, **more)


@pytest.fixture
def step(policy, known):
    def run(rows, c=None, answers=None, held=(), hidden=frozenset()):
        c = c or check()
        found = lawcheck.steps(
            view(rows, known, hidden=hidden), c, Knowledge(policy), lawcheck.book([c]), answers or {}, held
        )
        return [(s.kind, s.what) for s in found]

    return run


ASK, PROOF = (actions.ASK_POLICY, ("Q1",)), (actions.PROOF, (DOCUMENT,))


def test_the_answer_to_the_question_does_not_end_the_work(step):
    """The fault of 7eeaa3a: once policy accepted sending online, the document was forgotten."""
    rows = changed(**ONLINE_ONLY)
    assert step(rows) == [ASK]
    assert step(rows, answers={"Q1": "có"}) == [PROOF]
    assert step(rows, answers={"Q1": "có"}, held=["R07"]) == []
    assert step(rows, answers={"Q1": "không"}) == [(actions.CONFIRM, ("R07",))]


def test_a_point_that_is_already_a_question_is_not_asked_a_second_time(step):
    assert lawcheck.book([check()]) == {}
    assert lawcheck.book([check(control=None)]).keys() == {"L.V1"}  # Q1 is about controls of v9.0


SAME_TIME = next(v for v in assume.variants(R07) if v.axis == assume.INSTANT)


@pytest.mark.parametrize(
    ("state", "answers", "first"),
    [
        ("accepted", {}, (actions.ASK_POLICY, ("L.V2",))),
        ("accepted", {"L.V2": "có"}, PROOF),
        ("accepted", {"L.V2": "không"}, (actions.CHECK_TIME, (SENT,))),
        ("undecided", {}, (actions.CHECK_TIME, (SENT,))),
        ("undecided", {"L.V2": "có"}, (actions.CHECK_TIME, (SENT,))),  # answered before it was withdrawn
        ("refused", {}, (actions.CHECK_TIME, (SENT,))),
        ("refused", {"L.V2": "có"}, (actions.CHECK_TIME, (SENT,))),
    ],
)
def test_what_the_form_says_about_a_reading_decides_the_step(step, state, answers, first):
    """Sent and accepted at one instant. Q1 to Q6 are there, and the first is already answered."""
    rows = changed(O_Accepted={TIME: next(r[TIME] for r in loan() if r["concept:name"] == SENT)})
    left = {} if state == "refused" else {"L.V2": SAME_TIME}
    c = check(left=left, pending=frozenset(left) if state == "undecided" else frozenset())
    found = step(rows, c, {"Q1": "có", **answers})
    assert found[0] == first and ((actions.DECIDE, ("L.V2",)) in found) is (state == "undecided")
    assert step(loan(), c, {"Q1": "có", **answers}) == [PROOF]  # an ordinary case never depends on it


def test_a_refused_reading_is_never_asked_about(step):
    assert step(changed(**ONLINE_ONLY), check(left={})) == [PROOF]


def test_a_right_order_asks_for_the_document_once_and_says_what_it_must_show(step, policy, known):
    assert step(loan()) == [PROOF] and step(loan(), held=["R07"]) == []
    c = check(claims=("khách đã nhận", "đủ nội dung"))
    (only,) = lawcheck.steps(view(loan(), known), c, Knowledge(policy), {}, {}, [])
    assert "khách đã nhận; đủ nội dung" in only.why
    assert step(loan(), check()._replace(document="")) == []  # the log shows everything


def test_another_offer_never_lends_its_evidence(step):
    other = [event(90, CREATE, 4, "User_2", EventID="B"), event(91, SENT, 6, "User_2", "B")]
    rows = sorted([*changed(**{SENT: None}), *other], key=lambda r: str(r[TIME]))
    assert step(rows, check(left={})) == [(actions.CONFIRM, ("R07",))]
    assert step(rows, check(control=None, left={}))[0] == (actions.FIND_RECORD, (SENT,))


def test_a_record_without_its_offer_or_with_a_wrong_time_is_checked_first(step):
    early = changed(**{SENT: {TIME: "2016-01-01T10:00:00+00:00"}})
    assert step(early, check(left={})) == [(actions.CHECK_TIME, (SENT,))]
    two = [event(90, CREATE, 4, "User_2", EventID="B"), *changed(**{SENT: {"OfferID": None}})]
    assert step(sorted(two, key=lambda r: str(r[TIME])), check(left={}))[0] == (actions.CHECK_LINK, (SENT,))


def test_nothing_is_done_when_nothing_calls_for_the_rule(step):
    assert step(changed(O_Accepted=None, A_Pending=None)) == []


def test_who_may_not_see_it_all_is_routed_whatever_is_there(step):
    hidden = frozenset({SENT, ONLINE})
    seen = [r for r in loan() if r["concept:name"] not in hidden]
    assert [k for k, _ in step(seen, hidden=hidden)] == [actions.ROUTE]
    # The trigger is hidden too: the answer may not tell whether it happened.
    more = hidden | {"O_Accepted"}
    kept = [r for r in seen if r["concept:name"] not in more]
    assert step(kept, hidden=more) == step([r for r in kept if r["concept:name"] != "A_Pending"], hidden=more)


def test_a_rule_v90_has_no_control_for_looks_for_the_record_before_it_accuses(step):
    c = check(WORK, None, {})
    assert step(loan(), c) == [(actions.FIND_RECORD, ("W_Validate application",)), (actions.CONFIRM, ("W",))]
    assert step(loan(), c, held=["W_Validate application"]) == [(actions.CONFIRM, ("W",))]
    # Having seen the document is not having looked for the record, and the other way round.
    assert step(loan(), c, held=["W"])[0][0] == actions.FIND_RECORD
    assert step(loan(), held=[SENT]) == [PROOF]


def test_a_rule_of_work_reads_begun_and_finished_apart(step):
    begun = event(95, "W_Validate application", 8, "User_3", life="start")
    rows = sorted([*loan(), begun], key=lambda r: str(r[TIME]))
    (state,) = (v for v in assume.variants(WORK) if v.axis == assume.STATE)
    c = check(WORK, None, {"W.V1": state})
    assert step(rows, c) == [(actions.ASK_POLICY, ("W.V1",))]
    assert step(rows, c, {"W.V1": "có"}) == [PROOF]


def test_ruling_out_every_channel_leaves_the_log_without_an_answer(step):
    both = {f"L.V{i}": v for i, v in enumerate(assume.variants(R07)) if v.axis == assume.CHANNEL}
    assert len(both) == 2
    assert (
        step(loan(), check(control=None, left=both), dict.fromkeys(both, "có"))[0][0] == actions.CHECK_RECORD
    )


def test_a_question_lapses_with_the_rule_it_reads():
    now, other = (lawcheck.book([check(r, None)]) for r in (R07, R07._replace(ties=True)))
    assert now["L.V1"].change != other["L.V1"].change and now["L.V1"].rules == ("L",)
    assert not now.keys() & questions.load().keys() and BOOK and READ
