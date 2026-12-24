"""From a drafted norm to candidates, to what a person confirmed, to one person's next steps."""

import json

import pytest

from lawkg.tests.test_join import QUOTE, drafted
from openlaw import questions
from v10 import desk, lawcheck, proofs, store, study
from v10.tests.test_actions import MODEL, ONLINE, ONLINE_ONLY, SENT, changed
from v10.tests.test_find import Model
from v90.base import rights, service
from v90.base.tests.conftest import loan
from v90.core.graph import CREATE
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


def test_a_confirmed_rule_becomes_a_check_with_the_readings_nobody_refused():
    (one,) = study.checks(CLAUSES, {}, [RULE], [])
    assert (one.control, one.document) == ("R07", "bản thông tin đã gửi")
    assert {v.choice for v in one.readings.values()} >= {ONLINE}
    refused = [n for n, v in one.readings.items() if v.choice == ONLINE]
    (less,) = study.checks(CLAUSES, {}, [RULE], refused)
    # Refused, and still known to be: an answer to Q1 that goes against the form has to be noticed.
    assert less.readings.keys() - less.refused == one.readings.keys() - set(refused)
    assert less.refused == {f"{RULE}.Q1"} and one.refused == frozenset()
    assert study.checks(CLAUSES, {}, [], []) == []  # nobody confirmed the rule
    (proven,) = study.checks(drafted(), {}, [RULE], [])
    assert proven.document == ""  # the draft says the activities prove the event fully


def _claimed(links, unseen):
    reply = {"claims": ["đã gửi", "đủ nội dung"], "unseen": unseen}
    reply["links"] = [{"activity": a, "support": s} for a, s in links]
    clauses = _with_gap()
    clauses["Art5(1)"]["claims"] = {"Art5(1).N1.E1": reply}
    return clauses


def test_the_claims_say_what_the_document_must_show_and_where_two_readings_of_the_log_differ():
    partial = _claimed([(SENT, "partial"), (ONLINE, "partial")], ["đủ nội dung"])
    assert study.checks(partial, {}, [RULE], [])[0].claims == ("đủ nội dung",)
    assert study.candidates(partial)[RULE]["disputed"] == []
    assert study.candidates(_claimed([(SENT, "partial")], ["đủ nội dung"]))[RULE]["disputed"] == [ONLINE]
    direct = _claimed([(SENT, "direct"), (ONLINE, "direct")], [])
    assert study.checks(direct, {}, [RULE], [])[0].document == ""


def test_a_draft_also_asks_what_the_linked_activities_leave_unproven(monkeypatch):
    monkeypatch.setattr(study.extract, "draft", lambda client, name: CLAUSES[name])
    asked = {}
    monkeypatch.setattr(
        study.proofs, "claims", lambda client, text, events: asked.update(events) or {"x": None}
    )
    out = study.draft(None, ["Art5(1)"])
    assert set(asked) == {"Art5(1).N1.E1", "Art5(1).N1.E2"} and out["Art5(1)"]["claims"] == {"x": None}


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
    edited = {**form, "items": {**form["items"], one: {**form["items"][one], "question": "khác"}}}
    with pytest.raises(ValueError, match="câu chữ"):  # approved words that were never the candidate's
        store.verified(found, edited)
    assert store.form(found, edited)["items"][one]["decision"] == ""
    form["items"][one]["decision"] = "yes"
    with pytest.raises(ValueError, match="decision"):
        store.verified(found, form)


def test_a_reading_waits_for_its_rule():
    found = study.candidates(CLAUSES)
    form = store.form(found) | {"reviewer": "người duyệt"}
    reading = next(n for n, x in found.items() if x["type"] == "reading")
    form["items"][reading]["decision"] = "có"
    assert store.verified(found, form) == {}
    form["items"][RULE]["decision"] = "có"
    assert set(store.verified(found, form)) == {RULE, reading}
    form["items"][RULE]["decision"] = "không"
    assert store.verified(found, form) == {} and set(store.decided(found, form, "không")) == {RULE}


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
    found = study.candidates(CLAUSES)
    online = [n for n, x in found.items() if x.get("choice") == ONLINE]
    others = [n for n, x in found.items() if x["type"] == "reading" and n not in online]
    checks = study.checks(CLAUSES, {}, [RULE, *online], others)
    book = BOOK | lawcheck.book(checks)
    ledger, answers = (
        service.Ledger(tmp_path / "log.jsonl"),
        store.Answers(tmp_path / "a.json", book, "law"),
    )

    def run(rows, person="User_3", rule="R07", cut=0.3, held=(), exceptions=None, checks=checks):
        d = desk.Desk(policy, MODEL, known, flat_gate(cut), BOOK, checks, exceptions or {})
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
    monkeypatch.setattr(desk, "_look", _look_of_an_auditor)
    rows = changed(**ONLINE_ONLY)
    assert "Hỏi người phụ trách chính sách" in ask(rows)[0]
    assert "đang chờ trả lời" in ask(rows)[0]
    assert ask.answers.waiting() == ["Q1"]
    ask.answers.settle("Q1", "có", "người phụ trách")
    assert ask(rows)[0].startswith("[R07] Xem tài liệu") and ask(rows, held=["R07"]) == [desk.DONE]


def _look_of_an_auditor(d, rows, access, _look=desk._look):
    return _look(d, rows, rights.Access(access.person, rights.AUDITOR, access.purpose, None))


LISTED = "This Directive shall not apply to the following: "
MORTGAGE = {"source": "Art2(2)", "point": "(a)", "quote": LISTED + "(a) credit secured by a mortgage"}
AMOUNT = {
    "source": "Art2(2)",
    "point": "(c)",
    "quote": LISTED + "(c) a total amount of credit less than EUR 200 or more than EUR 75 000",
}


@pytest.mark.parametrize(
    ("amount", "kind", "reminded"),
    [(90000.0, "SCOPE", False), (10000.0, "PROOF", False), (None, "PROOF", True), (0.0, "PROOF", True)],
)
def test_a_confirmed_exception_changes_what_is_asked(ask, monkeypatch, amount, kind, reminded):
    """It applies, it does not, or the record does not say: three different answers."""
    monkeypatch.setattr(desk, "_look", _look_of_an_auditor)
    rows, only = changed(**{CREATE: {"OfferedAmount": amount}}), {"Art5(1)": [AMOUNT]}
    said = ask(rows, exceptions=only)
    assert said[0].startswith("[R07] " + desk.SAY[kind].split("{")[0])
    assert any("có áp dụng không: Art2(2)" in x for x in said) is reminded
    whole = ask(rows, exceptions=only, rule=None)  # the whole case says the same as one rule
    assert any("Có thể nằm ngoài phạm vi" in x and "R07" in x for x in whole) is (kind == "SCOPE")
    assert ask(rows) == [x for x in ask(rows) if "ngoài phạm vi" not in x]  # nobody confirmed it


def test_an_exception_no_log_can_settle_stays_a_reminder(ask, monkeypatch):
    monkeypatch.setattr(desk, "_look", _look_of_an_auditor)
    said = ask(loan(), exceptions={"Art5(1)": [MORTGAGE]})
    assert said[0].startswith("[R07] Xem tài liệu") and said[-1].endswith(MORTGAGE["quote"])
    assert said[-1] in ask(loan(), exceptions={"Art5(1)": [MORTGAGE]}, rule=None)


def test_without_a_confirmed_rule_a_right_order_is_not_called_finished(ask, monkeypatch):
    monkeypatch.setattr(desk, "_look", _look_of_an_auditor)
    assert ask(loan(), checks=[]) == [desk.UNKNOWN_PROOF.format(rules="R07")]
    rows = changed(**ONLINE_ONLY)
    assert "Hỏi người phụ trách" in ask(rows, checks=[])[0]
    ask.answers.settle("Q1", "có", "người phụ trách")  # right only because policy says so
    assert ask(rows, checks=[]) == [desk.UNKNOWN_PROOF.format(rules="R07")]
    assert ask(changed(O_Accepted=None, A_Pending=None), checks=[]) == [desk.DONE]  # nothing calls for it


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
