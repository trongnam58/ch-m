"""Faults of the independent check ĐL01 (24-12-2026), and the cases beside them its report asks for.

Its own ten tests are in research/iciit2027/handoff/bang-chung/kiem_doc_lap.py and stay as they were.
"""

import json

import pytest

from v10 import __main__ as cli
from v10 import desk, trial, usertest
from v10.tests.test_actions import ONLINE, ONLINE_ONLY, SENT, changed
from v10.tests.test_controls import TASK, _line
from v10.tests.test_flow import ACCEPT, FOUND, QUESTION, RULE, Bench, _drafting
from v90.base.tests.conftest import event, loan
from v90.core.graph import ACT, CREATE, TIME
from v90.core.sql import sql
from v90.tests.conftest import flat_gate

OWNER = ("--person", "người phụ trách giả lập")
LIMIT = "Art2(2)(c)"


@pytest.fixture
def screen(tmp_path, monkeypatch, capsys, world, policy):
    return Bench(tmp_path, monkeypatch, capsys, world, policy)


def _study(person, mail="direct", online="direct", signed="direct"):
    """The model says of each activity by itself how much of the claims it shows."""
    replies = list(_drafting("direct"))
    support = {SENT: mail, ONLINE: online}
    given = {k: {**x, "links": [dict(y) for y in x["links"]]} for k, x in replies[2].items()}
    for link in given["Art5(1).N1.E1"]["links"]:
        link["support"] = support[link["activity"]]
    given["Art5(1).N1.E2"]["links"][0]["support"] = signed
    if signed == "partial":
        given["Art5(1).N1.E2"]["unseen"] = given["Art5(1).N1.E2"]["claims"]
    replies[2] = given
    person.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *replies))
    person.decide(**ACCEPT)
    return person


def _sorted(rows):
    return sorted(rows, key=lambda r: str(r[TIME]))


# --- A. how well a claim is shown belongs to the activity, and to the offer it happened on --


@pytest.mark.parametrize(("mail", "online"), [("partial", "direct"), ("direct", "partial")])
def test_the_request_names_the_channel_and_every_claim_that_may_be_missing(screen, mail, online):
    person = _study(screen, mail, online)
    if online == "partial":
        person.case(changed(**ONLINE_ONLY))
        person.say("answer", "Q1", "--say", "có", *OWNER)
    (said,) = person.next("--rule", "R07")
    assert "Xem tài liệu" in said and (SENT if mail == "partial" else ONLINE) in said
    assert "đã gửi" in said and "đủ nội dung" in said  # nobody said which of the two is missing
    assert person.next("--rule", "R07", "--have", "R07") == [desk.DONE]
    assert person.form()["items"][RULE]["partial"].keys() == {SENT if mail == "partial" else ONLINE}


def test_a_channel_that_shows_it_all_needs_no_document(screen):
    person = _study(screen, online="partial")
    assert person.next("--rule", "R07") == [desk.DONE]  # sent by mail as well, which shows every claim


def test_the_channel_that_shows_it_all_has_to_be_of_the_same_offer(screen):
    """Offer A went out online only. Offer B was sent by mail, and that says nothing about A."""
    person = _study(screen, online="partial")
    person.say("answer", "Q1", "--say", "có", *OWNER)
    other = [event(90, CREATE, 4, "User_2", EventID="B"), event(91, SENT, 6, "User_2", "B")]
    person.case(_sorted([*changed(**ONLINE_ONLY), *other]))
    assert ONLINE in person.next("--rule", "R07")[0] and "Xem tài liệu" in person.next("--rule", "R07")[0]
    # The other way round: B went out online only, and nobody signed B.
    person.case(_sorted([*loan(), other[0], {**other[1], ACT: ONLINE}]))
    assert person.next("--rule", "R07") == [desk.DONE]


def test_a_channel_policy_does_not_count_lends_no_evidence(screen):
    """Sent by both channels. Only the online one shows every claim, and policy does not count it."""
    person = _study(screen, mail="partial")
    first = next(r for r in loan() if r[ACT] == SENT)
    person.case(_sorted([*loan(), {**first, ACT: ONLINE, "EventID": "x9"}]))
    assert "Xem tài liệu" in person.next("--rule", "R07")[0]  # nobody has settled the point yet
    person.say("answer", "Q1", "--say", "không", *OWNER)
    assert "Xem tài liệu" in person.next("--rule", "R07")[0]
    person.say("answer", "Q1", "--say", "có", *OWNER)
    assert person.next("--rule", "R07") == [desk.DONE]


def test_the_event_that_calls_for_the_duty_may_be_shown_in_part_too(screen):
    (said,) = _study(screen, signed="partial").next("--rule", "R07")
    assert "Xem tài liệu" in said and "đã nhận offer" in said


def test_an_approval_lapses_when_the_support_of_a_channel_changes(screen):
    before = _study(screen).form()["items"][RULE]["digest"]
    state = json.loads(cli.DRAFT.read_text(encoding="utf-8"))
    for link in state["clauses"]["Art5(1)"]["claims"]["Art5(1).N1.E1"]["links"]:
        link["support"] = "partial" if link["activity"] == ONLINE else "direct"
    cli._write(cli.DRAFT, state)
    screen.say("law")
    item = screen.form()["items"][RULE]
    assert item["digest"] != before and item["decision"] == ""


# --- B. seeing the document and settling the scope are two things ---------------------------


@pytest.fixture
def limited(screen):
    screen.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *_drafting()))
    screen.decide(**ACCEPT, **{LIMIT: "có"})
    return screen


def _warns(lines):
    return any("phạm vi" in x or "có áp dụng" in x for x in lines)


@pytest.mark.parametrize("amount", [90000.0, None], ids=["outside", "unknown"])
@pytest.mark.parametrize("one", [("--rule", "R07"), ()], ids=["one rule", "whole case"])
def test_the_scope_stays_open_until_somebody_settles_it(limited, amount, one):
    limited.case(changed(**{CREATE: {"OfferedAmount": amount}}))
    for held in ((), ("--have", "R07"), ("--have", "R07", "--have", RULE)):
        assert _warns(limited.next(*one, *held))
    inside = limited.next(*one, "--scope", f"{LIMIT}=trong")
    assert not _warns(inside) and any("Xem tài liệu" in x for x in inside)
    seen = limited.next(*one, "--scope", f"{LIMIT}=trong", "--have", "R07")
    assert not _warns(seen) and not any("Xem tài liệu" in x for x in seen)
    out = limited.next(*one, "--scope", f"{LIMIT}=ngoài")
    assert any("đã được ghi là nằm ngoài" in x for x in out) and not any("Xem tài liệu" in x for x in out)


@pytest.mark.parametrize("one", [("--rule", "R07"), ()], ids=["one rule", "whole case"])
def test_an_amount_inside_the_limits_never_warns(limited, one):
    limited.case(changed(**{CREATE: {"OfferedAmount": 9000.0}}))
    assert not _warns(limited.next(*one)) and not _warns(limited.next(*one, "--have", "R07"))
    assert limited.next("--rule", "R07", "--have", "R07") == [desk.DONE]


def test_a_right_order_the_log_shows_in_full_still_has_a_scope(screen):
    person = _study(screen)
    person.decide(**{LIMIT: "có"})
    assert person.next("--rule", "R07") == [desk.DONE]
    for amount in (90000.0, None):
        person.case(changed(**{CREATE: {"OfferedAmount": amount}}))
        assert _warns(person.next("--rule", "R07"))
    person.case(changed(O_Accepted=None, A_Pending=None, **{CREATE: {"OfferedAmount": 90000.0}}))
    assert person.next("--rule", "R07") == [desk.DONE]  # nothing calls for the clause


@pytest.mark.parametrize("given", ["Art2(2)(c)", "Art2(2)(c)=yes", "Art2(2)(a)=trong"])
def test_only_a_confirmed_exception_can_be_settled(limited, given):
    with pytest.raises(SystemExit, match="--scope"):
        limited.next("--scope", given)


# --- C and D. what a sheet may say ----------------------------------------------------------


@pytest.mark.parametrize("minutes", ["-0.5", "-inf", "nan", "Infinity", "", "hai"])
def test_minutes_are_a_finite_number(minutes):
    with pytest.raises(ValueError):
        usertest.score([TASK], {"X": [_line(minutes=minutes)], "Y": []})


@pytest.mark.parametrize("name", ["P01", " p01 "])
def test_a_person_is_in_one_group_whatever_they_left_undone(name):
    tasks = [TASK, TASK | {"task": "T02", "hint for": "Y"}]
    with pytest.raises(ValueError, match="hai nhóm"):
        usertest.score(tasks, {"X": [_line()], "Y": [_line(person=name, task="T02")]})
    two = usertest.score(tasks, {"X": [_line()], "Y": [_line(person="P02", task="T02")]})
    assert two["people"] == 2


def test_an_answer_without_a_person_is_refused():
    with pytest.raises(ValueError, match="sai mẫu"):
        usertest.score([TASK], {"X": [_line(person=" ")], "Y": []})


# --- which request helps --------------------------------------------------------------------


def _key(world, rows, hidden=frozenset(), clean=None):
    clean = loan() if clean is None else clean
    seen = [r for r in rows if r[ACT] not in hidden]
    truth = sql(clean, True)["R07"]
    return usertest.helpful(seen, rows, clean, "R07", truth, hidden)


def test_a_request_helps_only_when_it_changes_what_the_person_sees(world):
    lost = changed(**{SENT: None})
    assert _key(world, lost) == {"useful": [SENT], "confirms": []}
    # The plain log already says so: no request brings anything new, it can only confirm.
    same = _key(world, loan())
    assert same["useful"] == [] and SENT in same["confirms"]


def test_what_a_person_may_not_see_is_new_to_them_and_reached_by_passing_it_on(world):
    hidden = frozenset({SENT})
    assert _key(world, loan(), hidden) == {"useful": [SENT], "confirms": []}
    # That the visible part happens to say the truth does not make it known.
    never = changed(**{SENT: None})
    assert _key(world, never, hidden, clean=never)["useful"] == [SENT]


def test_a_task_never_calls_an_unchanged_visible_record_useful(world):
    from openlaw import questions

    habit = dict.fromkeys(usertest.RULES, CREATE)
    setting = trial.Setting(world, [flat_gate(0.3)], questions.load(), habit)
    made = usertest.make(setting, 24, "test")
    assert made and all(not (set(t["useful"]) & set(t["confirms"])) for t in made)
    for t in made:
        assert (t["useful"] or t["confirms"]) if t["answer"] == usertest.UNSURE else not t["useful"]


def test_confirming_asking_for_more_and_passing_on_are_counted_apart():
    sure = TASK | {"useful": [], "confirms": ["A"], "withheld": []}
    lines = [_line(requests="A"), _line(person="P02", requests="C"), _line(person="P03")]
    got = usertest.score([sure], {"X": lines, "Y": []})[usertest.WITH]
    assert (got["confirm only"], got["redundant"], got["missed"]) == (1, 1, 0)
    assert (got["open"], got["can settle"]) == (3, 0)


def test_asking_for_what_is_withheld_does_not_settle_the_task():
    hidden = TASK | {"useful": ["B"]}
    got = usertest.score([hidden], {"X": [_line(requests="B")], "Y": []})[usertest.WITH]
    assert (got["missed"], got["no right"], got["can settle"]) == (1, 1, 1)
