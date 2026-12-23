import pytest

from v10 import assume, rules
from v10.tests.test_find import Model
from v90.core.sql import NO, YES

SENT, ONLINE, DONE = "O_Sent (mail and online)", "O_Sent (online only)", "O_Accepted"
R07 = rules.Rule("N.Q1", rules.BEFORE, (DONE,), ((SENT, ONLINE),), same_offer=True, gaps=("nội dung",))
LAW = "the creditor shall provide the consumer with the information needed before the consumer is bound"


def by_axis(rule):
    return {(v.axis, v.choice): v for v in assume.variants(rule)}


def test_the_channel_is_an_assumption_of_its_own():
    v = by_axis(R07)[assume.CHANNEL, ONLINE]
    assert v.rule.needed == ((SENT,),)
    assert (rules.verdict(R07, v.case), rules.verdict(v.rule, v.case)) == (YES, NO)
    assert any(r["concept:name"] == ONLINE for r in v.case)


def test_every_variant_has_a_case_that_tells_it_apart():
    work = rules.Rule("W", rules.BEFORE, (DONE,), (("W_Validate application",),))
    late = rules.Rule(
        "L", rules.AFTER, ("A_Cancelled",), (("O_Cancelled",),), within=(30, "day"), calendar=True
    )
    for rule in (R07, work, late):
        found = assume.variants(rule)
        assert found
        for v in found:
            assert rules.verdict(rule, v.case) != rules.verdict(v.rule, v.case)
    assert (assume.STATE, "") in by_axis(work) and (assume.STATE, "") not in by_axis(R07)
    assert (assume.DAYS, "") in by_axis(late) and (assume.DAYS, "") not in by_axis(R07)
    assert (assume.DAYS, "") not in by_axis(late._replace(within=(1, "month")))


def test_two_wordings_of_one_reading_are_not_two_readings():
    same = R07._replace(id="other", needed=((ONLINE, SENT),), gaps=())
    assert assume.separate(R07, same) is None


def test_the_shortest_case_is_given():
    v = by_axis(R07)[assume.OFFER, ""]
    steps = [r for r in v.case if r["concept:name"] != "O_Create Offer"]
    assert len(steps) == 2 and len({r["OfferID"] for r in steps}) == 2


def said(**change):
    return {"axis": assume.CHANNEL, "choice": ONLINE, "words": "provide the consumer with the information",
            "why": "không nói kênh nào"} | change  # fmt: skip


def test_the_model_points_at_words_of_the_law_for_each_open_choice():
    client = Model({"open": [said()]})
    (v,) = assume.propose(client, LAW, R07)
    assert (v.axis, v.choice, v.words) == (
        assume.CHANNEL,
        ONLINE,
        "provide the consumer with the information",
    )


@pytest.mark.parametrize(
    "bad", [{"words": "by post only"}, {"axis": assume.STATE, "choice": ""}, {"choice": "A_Denied"}]
)
def test_a_choice_without_words_or_effect_is_refused(bad):
    assert assume.propose(Model(*[{"open": [said(**bad)]}] * 3), LAW, R07) is None
    assert len(assume.propose(Model({"open": [said(**bad)]}, {"open": [said()]}), LAW, R07)) == 1


def test_nothing_open_is_an_answer():
    assert assume.propose(Model({"open": []}), LAW, R07) == []
