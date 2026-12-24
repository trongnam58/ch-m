"""A duty with a period, a right with a period and a ban, on both sides of the last day (K1, K7)."""

import pytest

from lawkg.tests.test_norm_checks import BAN, DUE, DUTY, RIGHT
from v10 import rules

A, B = "O_Returned", "O_Refused"


def linked(norm, first=A, second=B):
    named = (("X.N1.E1", first), ("X.N1.E2", second))
    links = {e: {"options": [{"activities": [a], "gap": ""}] if a else [], "missing": ""} for e, a in named}
    return rules.compile_norm("X.N1", norm | {"problems": []}, links)


def judged(rule, *steps):
    return rules.verdict(rule, rules.trace([rules._made("a", 500), *steps]))


@pytest.fixture
def due():
    (rule,) = linked(DUE)
    return rule


@pytest.mark.parametrize("day, verdict", [(13, rules.YES), (14, rules.YES), (15, rules.NO)])
def test_before_on_and_after_the_last_day(due, day, verdict):
    assert judged(due, (A, 0, "a"), (B, day, "a")) == verdict


def test_nothing_done_is_a_breach_only_after_the_period(due):
    assert judged(due, (A, 0, "a"), (rules.OTHER, 14, "")) == rules.UNK
    assert judged(due, (A, 0, "a"), (rules.OTHER, 15, "")) == rules.NO
    assert rules.deadlines(due, rules.trace([rules._made("a", 500), (A, 0, "a")])) == ["2016-03-15"]


def test_without_the_start_nothing_is_due(due):
    assert judged(due, (B, 3, "a")) == rules.OFF
    log = rules.trace([rules._made("a", 500), (A, 0, "a"), (B, 3, "a")])
    undated = [r | {"time:timestamp": None} if r["concept:name"] == A else r for r in log]
    assert rules.verdict(due, undated) == rules.UNK


def test_every_start_has_a_period_of_its_own(due):
    assert judged(due, (A, 0, "a"), (B, 5, "a"), (A, 20, "a"), (rules.OTHER, 40, "")) == rules.NO


def test_a_month_is_counted_by_the_calendar():
    (rule,) = linked(DUE | {"limit": "one month", "quote": DUE["quote"].replace("14 days", "one month")})
    assert rule.within == (1, "month")
    assert judged(rule, (A, 0, "a"), (B, 31, "a")) == rules.YES  # 1 March to 1 April
    assert judged(rule, (A, 0, "a"), (B, 32, "a")) == rules.NO


def test_a_ban_until_an_event_never_asks_for_the_banned_act():
    (rule,) = linked(BAN)  # A: the fee is collected, B: the agreement is signed
    assert rule.ban
    assert judged(rule, (B, 1, "a")) == rules.OFF  # no fee at all is no fault
    assert judged(rule, (A, 0, "a"), (B, 1, "a")) == rules.NO
    assert judged(rule, (B, 0, "a"), (A, 1, "a")) == rules.YES


def test_the_duty_with_the_same_words_asks_for_the_act():
    (rule,) = linked(DUTY)
    assert not rule.ban
    assert judged(rule, (B, 1, "a")) == rules.NO
    assert judged(rule, (A, 0, "a"), (B, 1, "a")) == rules.YES


def test_a_right_gives_no_rule_and_an_event_the_log_lacks_gives_a_reason():
    assert linked(RIGHT) == []
    assert linked(DUE, first="") == []
    links = {"X.N1.E1": {"options": []}, "X.N1.E2": {"options": [{"activities": [B], "gap": ""}]}}
    assert "Nhật ký không ghi" in rules.unlinked("X.N1", DUE | {"problems": []}, links)
