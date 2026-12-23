"""From a drafted norm to candidates, to what a person confirmed, to one person's next steps."""

import json

import pytest

from lawkg.tests.test_join import QUOTE, drafted
from openlaw import questions
from v10 import desk, proofs, store, study
from v10.tests.test_actions import MODEL, ONLINE, ONLINE_ONLY, SENT, changed
from v10.tests.test_find import Model
from v90.base import rights, service
from v90.base.tests.conftest import loan
from v90.tests.conftest import flat_gate


def _with_gap():
    clauses = drafted()
    first = clauses["Art5(1)"]["links"]["Art5(1).N1.E1"]
    first["options"] = [{**o, "gap": "log không cho thấy nội dung"} for o in first["options"]]
    return clauses


CLAUSES = _with_gap()
BOOK, RULE = questions.load(), "Art5(1).N1.Q1"


# --- candidates and what a person confirmed ---------------------------------------------


def test_a_norm_becomes_a_rule_its_readings_and_its_exceptions():
    found = study.candidates(CLAUSES)
    rule = next(x for x in found.values() if x["type"] == "rule")
    assert rule["quote"] == QUOTE and rule["rule"]["trigger"] == ["O_Accepted"]
    assert {x["choice"] for x in found.values() if x["type"] == "reading"} >= {ONLINE}
    assert {x["source"] for x in found.values() if x["type"] == "exception"} >= {"Art2(2)", "Art2(3)"}
    assert all("status" not in x for x in found.values())


def test_the_document_of_a_norm_reaches_the_control_that_checks_the_same_order():
    assert study.documents(CLAUSES, [RULE]) == {"R07": "bản thông tin đã gửi"}
    assert study.documents(CLAUSES, []) == {}  # nobody confirmed the rule
    assert study.documents(drafted(), [RULE]) == {}  # the draft says the activities prove the event fully


def test_nothing_is_verified_until_a_named_person_says_so():
    found = study.candidates(CLAUSES)
    form = store.form(found)
    one = next(iter(found))
    assert store.verified(found, form) == {}
    form["items"][one]["decision"] = "có"
    assert store.verified(found, form) == {}  # no name
    form["reviewer"] = "người duyệt"
    assert set(store.verified(found, form)) == {one}
    changed_words = {**found, one: {**found[one], "quote": "other words"}}
    assert store.verified(changed_words, form) == {}
    assert store.form(found, form)["items"][one]["decision"] == "có"
    assert store.form(changed_words, form)["items"][one]["decision"] == ""
    assert store.form({}, form)["items"][one]["decision"] == "có"  # a shorter draft takes nothing back
    form["items"][one]["decision"] = "yes"
    with pytest.raises(ValueError, match="decision"):
        store.verified(found, form)


def test_the_trusted_graph_holds_the_law_and_the_confirmed_part_only():
    found = study.candidates(CLAUSES)
    one = next(n for n, x in found.items() if x["type"] == "exception")
    whole = study.build(CLAUSES, found, {one: found[one]})
    kept = study.trusted(whole)
    assert {n.id for n in kept.nodes} & set(found) == {one}
    assert not [n for n in kept.nodes if n.label == "Norm"] and kept.validate() == []
    refers = {(e.source, e.target) for e in whole.edges if e.type == "REFERS_TO"}
    assert ("Art25(2)", "Art5") not in refers


# --- answers of the policy owner ---------------------------------------------------------


def test_a_question_is_put_once_and_its_answer_lapses_with_the_law(tmp_path):
    path = tmp_path / "answers.json"
    a = store.Answers(path, BOOK, "law-1")
    assert a.raise_once(["Q1", "Q1"]) == ["Q1"] and a.raise_once(["Q1"]) == []
    assert a.waiting() == ["Q1"] and a.current() == {}
    a.settle("Q1", "có", "người phụ trách")
    assert a.current() == {"Q1": "có"} and a.waiting() == [] and a.raise_once(["Q1"]) == []
    assert store.Answers(path, BOOK, "law-2").current() == {}
    reworded = {**BOOK, "Q1": BOOK["Q1"]._replace(ask="khác")}
    assert store.Answers(path, reworded, "law-1").current() == {}
    for bad in (("Q9", "có", "x"), ("Q1", "yes", "x"), ("Q1", "có", " ")):
        with pytest.raises(ValueError):
            a.settle(*bad)


# --- one person, one case ----------------------------------------------------------------


@pytest.fixture
def ask(policy, known, tmp_path):
    ledger, answers = service.Ledger(tmp_path / "log.jsonl"), store.Answers(tmp_path / "a.json", BOOK, "law")

    def run(rows, person="User_3", rule="R07", cut=0.3, held=(), exceptions=None):
        d = desk.Desk(
            policy, MODEL, known, flat_gate(cut), BOOK, study.documents(CLAUSES, [RULE]), exceptions or {}
        )
        return desk.ask(d, {"C1": rows}, ledger, answers, person, rights.HANDLE, "C1", rule, held)

    run.ledger, run.answers = ledger, answers
    return run


def test_a_stranger_and_an_unknown_case_look_the_same(ask):
    assert ask(loan(), person="Nobody") == ask([]) == [service.REFUSED]


def test_editing_what_is_withheld_never_changes_the_steps(ask, policy):
    rows = loan()
    access = rights.decide(policy, "User_3", rights.HANDLE, rows)
    hidden = [i for i, r in enumerate(rows) if not access.sees(r)]
    first = ask(rows, rule=None)
    assert hidden
    for i in hidden:
        edited = [{**r, "OfferedAmount": 1.0, "EventID": "Z"} if j == i else r for j, r in enumerate(rows)]
        assert ask(edited, rule=None) == first


def test_every_question_leaves_a_lawful_trail(ask, policy):
    ask(loan())
    ask(loan(), person="Nobody")
    lines = ask.ledger.lines()
    assert tuple(e["event"] for e in lines) == service.PATHS[1] + service.PATHS[0]
    cases, policies = {"C1": loan()}, {rights.version(policy): policy}
    assert service.audit(lines, policies, cases) == {k: [] for k in service.PROBLEMS}


def test_a_policy_question_waits_and_then_stays_settled(ask, monkeypatch):
    monkeypatch.setattr(desk, "work", _work_of_an_auditor)
    rows = changed(**ONLINE_ONLY)
    assert "Hỏi người phụ trách chính sách" in ask(rows)[0]
    assert "đang chờ trả lời" in ask(rows)[0]
    ask.answers.settle("Q1", "có", "người phụ trách")
    assert ask(rows)[0].startswith("[R07] Xem tài liệu") or ask(rows) == [desk.DONE]


def _work_of_an_auditor(d, rows, access, codes, answers, held, _work=desk.work):
    return _work(
        d, rows, rights.Access(access.person, rights.AUDITOR, access.purpose, None), codes, answers, held
    )


def test_a_confirmed_exception_is_read_first(ask):
    known = {"Art5(1)": [{"quote": "This Directive shall not apply to"}]}
    assert ask(loan(), exceptions=known)[-1].endswith("This Directive shall not apply to")


# --- how strongly an activity shows an event ----------------------------------------------


def one(claims, links, unseen):
    return {
        "E01": {
            "claims": claims,
            "links": [{"activity": a, "support": s} for a, s in links],
            "unseen": unseen,
        }
    }


def test_a_link_and_an_unseen_claim_must_agree():
    assert proofs.faults(one(["đã gửi", "đủ nội dung"], [(SENT, "partial")], ["đủ nội dung"])) == []
    assert proofs.faults(one(["đã gửi"], [(SENT, "direct")], [])) == []
    assert proofs.faults(one(["đã nhận"], [], ["đã nhận"])) == []
    for bad in (
        one([], [], []),
        one(["a"], [(SENT, "direct")], ["a"]),
        one(["a"], [(SENT, "partial")], []),
        one(["a"], [], []),
        one(["a"], [(SENT, "partial"), (SENT, "direct")], ["a"]),
        one(["a"], [(SENT, "partial")], ["b"]),
    ):
        assert proofs.faults(bad)


def test_the_key_against_itself_is_perfect_and_partial_events_count_apart():
    key = json.loads((proofs.source.ROOT / proofs.KEY).read_text(encoding="utf-8"))["answers"]
    whole = proofs.score(key)
    assert {x["f1"] for x in whole.values()} == {1.0}
    clear = {e: a for e, a in key.items() if e in proofs.CLEAR}
    assert proofs.score(clear)["without partial events"]["f1"] == 1.0
    assert proofs.score(clear)["all events"]["f1"] < 1.0


def test_a_refused_reply_is_none_and_not_an_empty_answer():
    groups = {e["clause"] for e in proofs.page()["events"]}
    out = proofs.ask(Model(*[{}] * (3 * len(groups))))
    assert len(out) == len(proofs.page()["events"]) and set(out.values()) == {None}
