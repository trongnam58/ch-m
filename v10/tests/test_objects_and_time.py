"""Is it the same offer, and is the time sound? One table, answered by hand.

The expected column was written from the law's sentence (this consumer gets the information on this
offer before accepting this offer) and not from any output of the engine or of the SQL of v9.0.
"""

import pytest

from v10 import actions, desk, lawcheck, rules
from v10.tests.test_actions import BOOK, MODEL, ONLINE, SENT
from v10.tests.test_lawcheck import DOCUMENT
from v90.base import rights
from v90.base.tests.conftest import event
from v90.core.graph import CREATE, LIFE, TIME
from v90.tests.conftest import flat_gate

ACCEPT = "O_Accepted"
RULE = rules.Rule("L", rules.BEFORE, (ACCEPT,), ((SENT, ONLINE),), same_offer=True, gaps=("nội dung",))
CHECK = lawcheck.Check(RULE, "Art5(1)", "R07", {}, DOCUMENT)


def made(name, day=5, **more):
    return event(10 + day, CREATE, day, "User_2", EventID=name, OfferedAmount=5000.0) | more


def sent(name, day=7, **more):
    return event(20 + day, SENT, day, "User_2", name) | more


def accepted(name, day=9, **more):
    return event(30 + day, ACCEPT, day, "User_2", name) | more


NO_TIME = {TIME: None}
TABLE = {
    "one offer, made, sent, accepted": (
        [made("A"), sent("A"), accepted("A")], rules.YES, actions.PROOF, DOCUMENT),
    "the sending does not say which offer": (
        [made("A"), sent(None), accepted("A")], rules.UNK, actions.CHECK_LINK, SENT),
    "the acceptance does not say which offer": (
        [made("A"), sent("A"), accepted(None)], rules.UNK, actions.CHECK_LINK, ACCEPT),
    "neither says which offer": (
        [made("A"), sent(None), accepted(None)], rules.UNK, actions.CHECK_LINK, (SENT, ACCEPT)),
    "two offers were made under one name": (
        [made("A"), made("A", 6), sent("A"), accepted("A")], rules.UNK, actions.CHECK_RECORD, CREATE),
    "B was sent and A accepted": (
        [made("A"), made("B"), sent("B"), accepted("A")], rules.NO, actions.CONFIRM, "R07"),
    "B was sent too, which A does not need": (
        [made("A"), made("B"), sent("A"), sent("B", 8), accepted("A")], rules.YES, actions.PROOF, DOCUMENT),
    "sent before it was made": (
        [sent("A", 3), made("A"), accepted("A")], rules.UNK, actions.CHECK_TIME, SENT),
    "accepted before it was made": (
        [accepted("A", 4), made("A"), sent("A")], rules.UNK, actions.CHECK_TIME, ACCEPT),
    "sent and accepted at one instant": (
        [made("A"), sent("A", 9), accepted("A", 9)], rules.UNK, actions.CHECK_TIME, SENT),
    "the sending has no time": (
        [made("A"), sent("A", 7, **NO_TIME), accepted("A")], rules.UNK, actions.CHECK_TIME, SENT),
    "the acceptance has no time": (
        [made("A"), sent("A"), accepted("A", 9, **NO_TIME)], rules.UNK, actions.CHECK_TIME, ACCEPT),
    "the sending was begun and not finished": (
        [made("A"), sent("A", 7, **{LIFE: "start"}), accepted("A")], rules.UNK, actions.CHECK_RECORD, SENT),
    "nobody recorded that the offer was made": (
        [sent("A"), accepted("A")], rules.UNK, actions.FIND_RECORD, CREATE),
    "sent after it was accepted": (
        [made("A"), accepted("A"), sent("A", 11)], rules.NO, actions.CONFIRM, "R07"),
}  # fmt: skip


@pytest.mark.parametrize("name", TABLE)
def test_the_rule_says_what_a_person_reading_the_log_would(name):
    rows, said, *_ = TABLE[name]
    assert rules.verdict(RULE, rows) == said


@pytest.mark.parametrize("confirmed", [True, False], ids=["confirmed rule", "v9.0 alone"])
@pytest.mark.parametrize("name", TABLE)
def test_the_first_step_names_what_to_verify(policy, known, name, confirmed):
    rows, _, kind, what = TABLE[name]
    d = desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [CHECK] if confirmed else [], {})
    viewer = rights.Access("", rights.AUDITOR, rights.HANDLE, None)
    found = [(s.kind, s.what[0]) for s in desk.work(d, rows, viewer, ["R07"], {}, [])]
    if not confirmed and kind == actions.PROOF:
        assert found == []  # no confirmed rule says which document; the screen says so, see test_study.py
    else:
        assert [k for k, _ in found] == [kind] and found[0][1] in (
            what if isinstance(what, tuple) else (what,)
        )
