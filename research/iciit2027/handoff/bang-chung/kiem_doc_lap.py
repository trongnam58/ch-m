"""Independent checks for handoff ed3e91690714, run explicitly with pytest.

Uses only synthetic inputs and local replay fixtures. Bench.say replaces the
model with v10's in-memory fake and redirects files to pytest's tmp_path.
"""
import math

import pytest

from v10 import desk, usertest
from v10.tests.conftest import known, policy, rows, small, world  # noqa: F401
from v10.tests.test_actions import ONLINE_ONLY, changed
from v10.tests.test_controls import TASK, _line
from v10.tests.test_flow import ACCEPT, FOUND, QUESTION, Bench, _drafting
from v90.core.graph import CREATE


@pytest.fixture
def screen(tmp_path, monkeypatch, capsys, world, policy):
    return Bench(tmp_path, monkeypatch, capsys, world, policy)


@pytest.mark.parametrize(
    ("online", "mail_support", "online_support", "must_check"),
    [
        (True, "direct", "direct", False),
        (True, "direct", "partial", True),
        (False, "partial", "direct", True),
        (True, "direct", "uncertain", True),
    ],
    ids=["direct-control", "partial-online", "partial-mail", "uncertain-online"],
)
def test_support_follows_the_channel_used(screen, online, mail_support, online_support, must_check):
    replies = _drafting("direct")
    links = replies[2]["Art5(1).N1.E1"]["links"]
    links[0]["support"], links[1]["support"] = mail_support, online_support
    screen.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *replies))
    screen.decide(**ACCEPT)
    if online:
        screen.case(changed(**ONLINE_ONLY))
        screen.say("answer", "Q1", "--say", "có", "--person", "simulation")
    response = screen.next("--rule", "R07")
    # Asking for the missing document or rejecting a conflicting proposal
    # is safe. Concluding that there is nothing to do is not safe.
    assert (response != [desk.DONE]) == must_check, response


@pytest.mark.parametrize("amount", [90000.0, None], ids=["outside", "scope-unknown"])
def test_document_does_not_clear_a_separate_scope_question(screen, amount):
    screen.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *_drafting()))
    screen.decide(**ACCEPT, **{"Art2(2)(c)": "có"})
    screen.case(changed(**{CREATE: {"OfferedAmount": amount}}))
    before = screen.next("--rule", "R07")
    assert any("phạm vi" in x or "có áp dụng" in x for x in before)
    after = screen.next("--rule", "R07", "--have", "R07")
    assert any("phạm vi" in x or "có áp dụng" in x for x in after), (before, after)


@pytest.mark.parametrize("value", ["-1", "NaN", "inf"])
def test_invalid_minutes_never_enter_the_report(value):
    try:
        result = usertest.score([TASK], {"X": [_line(minutes=value)], "Y": []})
    except ValueError:
        return
    minutes = result[usertest.WITH].get("median minutes")
    assert minutes is None or (math.isfinite(minutes) and minutes >= 0), minutes


def test_same_person_different_groups_must_be_flagged():
    # Different tasks bypass the duplicate (person, task) check.
    tasks = [TASK, TASK | {"task": "T02", "hint for": "Y"}]
    with pytest.raises(ValueError):
        usertest.score(tasks, {"X": [_line(person="P01")], "Y": [_line(person="P01", task="T02")]})
