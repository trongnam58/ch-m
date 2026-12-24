"""Faults a second reader found in the first repair of 7eeaa3a. Each test failed before its fix."""

import pytest

from lawkg.tests.test_join import drafted
from lawkg.tests.test_pipeline import event as link
from lawkg.tests.test_pipeline import option
from v10 import assume, bench, correlation, desk, lawcheck, rules, study, usertest
from v10.tests.test_actions import BOOK, MODEL, ONLINE, ONLINE_ONLY, SENT, changed
from v10.tests.test_controls import TASK, _line
from v10.tests.test_flow import ACCEPT, FOUND, QUESTION, RULE, UNSEEN, Bench, _drafting
from v10.tests.test_lawcheck import DOCUMENT, R07
from v90.base import rights
from v90.base.tests.conftest import loan
from v90.tests.conftest import flat_gate

ALL = rights.Access("", rights.AUDITOR, rights.HANDLE, None)
OWNER = ("--person", "người phụ trách giả lập")


@pytest.fixture
def bench_(tmp_path, monkeypatch, capsys, world, policy):
    return Bench(tmp_path, monkeypatch, capsys, world, policy)


def _study(person, open_=None, links=None):
    drafting = list(_drafting())
    if links is not None:
        drafting[1] = {"events": [links, drafting[1]["events"][1]]}
    if open_ is not None:
        drafting[-1] = {"open": open_}
    person.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *drafting))
    person.decide(**{RULE: "có"})
    person.case(changed(**ONLINE_ONLY))
    return person


# --- 1. an answer of policy counts, whatever the form says about the same point ------------


def test_the_question_is_put_when_the_model_did_not_list_the_reading(bench_):
    person = _study(bench_, open_=[])
    assert "Offer chỉ gửi bằng kênh online" in person.next("--rule", "R07")[0]
    person.say("answer", "Q1", "--say", "không", *OWNER)
    assert "Đối chiếu chứng từ" in person.next("--rule", "R07")[0]
    person.say("answer", "Q1", "--say", "có", *OWNER)
    assert "Xem tài liệu" in person.next("--rule", "R07")[0]


def test_an_answer_against_a_refused_reading_counts_and_the_clash_is_named(bench_):
    person = _study(bench_)
    person.decide(**{f"activity {ONLINE}": "không"})
    assert "Xem tài liệu" in person.next("--rule", "R07")[0]  # refused: nothing to ask
    person.say("answer", "Q1", "--say", "không", *OWNER)
    (said,) = person.next("--rule", "R07", "--have", "R07")
    assert "Đối chiếu chứng từ" in said and "phiếu duyệt đã từ chối" in said and "Q1" in said
    person.case(loan())  # sent by mail as well: the clash does not matter here
    assert "từ chối" not in person.next("--rule", "R07")[0]


def test_the_question_is_put_when_the_rule_never_named_the_channel(bench_):
    only = link("Art5(1).N1.E1", option(SENT, gap="không thấy nội dung"), missing="bản thông tin đã gửi")
    person = _study(bench_, open_=[], links=only)
    assert "Offer chỉ gửi bằng kênh online" in person.next("--rule", "R07")[0]
    person.say("answer", "Q1", "--say", "có", *OWNER)
    assert "Xem tài liệu" in person.next("--rule", "R07")[0]
    person.say("answer", "Q1", "--say", "không", *OWNER)
    assert "Đối chiếu chứng từ" in person.next("--rule", "R07")[0]


# --- 2. a guess is verified, whether or not a document is still to be seen -----------------


@pytest.mark.parametrize("held", [(), ("--have", "R07")])
def test_a_sending_without_its_offer_stays_to_be_verified(bench_, held):
    person = _study(bench_)
    person.decide(**ACCEPT)
    person.case(changed(**{SENT: {"OfferID": None}}))
    assert "Xác minh" in person.next("--rule", "R07", *held)[0]


# --- 3. one document seen is not the other one ---------------------------------------------


def test_two_documents_for_one_control_are_closed_one_by_one(policy, known):
    first = lawcheck.Check(R07, "Art5(1)", "R07", {}, DOCUMENT)
    second = lawcheck.Check(R07._replace(id="M"), "Art5(1)", "R07", {}, "hợp đồng đã ký")
    d = desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [first, second], {})

    def due(*held):
        return {s.what[0]: s.why for s in desk.work(d, loan(), ALL, ["R07"], {}, held)}

    assert due().keys() == {DOCUMENT, "hợp đồng đã ký"} == due("R07").keys()
    assert "--have L" in due()[DOCUMENT] and "--have M" in due()["hợp đồng đã ký"]
    assert due("L").keys() == {"hợp đồng đã ký"} and due("L", "M") == {}
    alone = d._replace(checks=[first])
    assert desk.work(alone, loan(), ALL, ["R07"], {}, ["R07"]) == []


def test_the_command_takes_the_code_of_a_confirmed_rule(bench_):
    person = _study(bench_)
    person.case(loan())
    assert person.next("--rule", "R07", "--have", RULE) == [desk.DONE]


# --- 4. a claim nobody can see in the log always needs a document --------------------------


@pytest.mark.parametrize(
    ("support", "unseen"), [("partial", [UNSEEN]), ("uncertain", []), ("uncertain", [UNSEEN])]
)
def test_a_claim_the_log_cannot_show_needs_a_document_though_the_link_names_no_gap(support, unseen):
    clauses = drafted()  # its links say that the activities prove the event fully
    links = [{"activity": a, "support": support} for a in (SENT, ONLINE)]
    clauses["Art5(1)"]["claims"] = {"Art5(1).N1.E1": {"claims": [UNSEEN], "links": links, "unseen": unseen}}
    (one,) = study.checks(clauses, {}, [RULE], [])
    assert one.document == "bản thông tin đã gửi"


# --- 5. a rule takes over only where it can put every question v9.0 puts -------------------


def test_a_rule_does_not_replace_a_control_whose_question_or_period_it_lacks():
    known = rules.catalogue()
    for code, clause in (("R15", "Art14(1)"), ("R16", "Art14(1)")):
        same = [c for c in (clause, *study.cited()) if code in study.matches(known[code], c)]
        assert same == []  # Q3 and Q4 are about when the period applies
    assert study.matches(known["R07"], "Art5(1)") == ["R07"]
    assert study.matches(known["R07"]._replace(within=(3, "day")), "Art5(1)") == []


# --- 6. blanking an approval retires its answer, though nobody asked a case in between -----


def test_making_the_form_again_retires_the_answers_of_what_was_withdrawn(bench_):
    person = _study(bench_)
    at = next(r["time:timestamp"] for r in loan() if r["concept:name"] == SENT)
    person.case(changed(O_Accepted={"time:timestamp": at}))
    person.decide(**ACCEPT, instant="có")
    own = next(n for n, x in person.form()["items"].items() if x.get("axis") == assume.INSTANT)
    person.say("answer", own, "--say", "có", *OWNER)
    assert "Xem tài liệu" in person.next("--rule", "R07")[0]
    person.decide(instant="")
    person.say("law")
    person.decide(instant="có")
    assert "Hỏi người phụ trách" in person.next("--rule", "R07")[0]


# --- 7 and 8. the score of a user test -----------------------------------------------------


def test_passing_every_task_on_is_not_a_perfect_score():
    lines = [_line(person=p, routed="có") for p in ("P01", "P02")]
    got = usertest.score([TASK], {"X": lines, "Y": []})[usertest.WITH]
    assert (got["missed"], got["needless route"], got["open"], got["concluded"]) == (2, 2, 2, 0)
    hidden = TASK | {"useful": ["B"]}  # what settles it is what this person may not see
    got = usertest.score([hidden], {"X": lines, "Y": []})[usertest.WITH]
    assert (got["missed"], got["needless route"], got["could route"]) == (0, 0, 2)


def test_one_person_answers_a_task_once():
    with pytest.raises(ValueError, match="hai lần"):
        usertest.score([TASK], {"X": [_line(), _line()], "Y": []})
    with pytest.raises(ValueError, match="hai lần"):
        usertest.score([TASK], {"X": [_line()], "Y": [_line()]})  # nobody is in both groups


# --- 10. the budget the title of an older test promised ------------------------------------


def test_no_arm_returns_more_than_the_budget():
    key = {n: q["answer"] for n, q in list(correlation.load().items())[:6]}
    text = {n: correlation.load()[n]["heading"] for n in key}

    class Greedy:
        def ask(self, body):
            return bench.stand_in(body)

    found = bench.picks(text, key, Greedy())
    assert found.keys() == set(bench.ARMS)
    assert max(len(given or ()) for arm in found.values() for given in arm.values()) <= bench.BUDGET
