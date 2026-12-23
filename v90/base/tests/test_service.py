"""End to end on small cases: no leak, uniform refusal, a log that shows breaches."""

import json
import random
from dataclasses import replace

import pytest

from v90.core import sql as controls
from v90.core.graph import ACT, TIME
from v90.logic import invariants

from .. import ask, llm, rights, service, study
from .conftest import RES, event, flat_gate, loan
from .test_rights import policy  # noqa: F401 - shared fixture

MODEL = invariants.mine([invariants.profile(loan())] * 6)


@pytest.fixture
def desk(policy):  # noqa: F811
    return service.Desk(policy, MODEL, flat_gate(0.4))


@pytest.fixture
def session(desk, tmp_path, rows):
    return service.Session(desk, {"C1": rows}, service.Ledger(tmp_path / "log.jsonl"))


def answers(desk, rows, person="User_3"):
    access = rights.decide(desk.policy, person, rights.HANDLE, rows)
    sight = desk.look(rows, access)
    return json.dumps([desk.overview(sight), *(desk.packet(sight, k) for k in sight.levels)])


def test_hidden_events_cannot_change_a_single_byte(desk, rows):
    """Delete, add, move or alter events the viewer may not see: same answers."""
    access = rights.decide(desk.policy, "User_3", rights.HANDLE, rows)
    base, rng = answers(desk, rows), random.Random(2)
    for _ in range(60):
        kept = [r for r in rows if access.sees(r) or rng.random() < 0.6]
        extra = [
            event(
                50 + i,
                rng.choice(("O_Created", "A_Concept", "X_New")),
                rng.randint(1, 28),
                rng.choice(("User_2", "User_1")),
                rng.choice(("E4", "E9", None)),
            )
            for i in range(rng.randint(0, 4))
        ]
        changed = [
            r if access.sees(r) else {**r, TIME: rng.choice((None, r[TIME])), "OfferID": "E9"} for r in kept
        ]
        assert answers(desk, controls.visible([*changed, *extra])) == base
    assert answers(desk, [r for r in rows if r[ACT] != "O_Accepted"]) != base


def test_answers_hold_no_identifier_and_no_date(desk, rows):
    text = answers(desk, rows)
    assert not any(i in text for i in ("Application_1", "User_", '"E4"', "2016-01", "9000"))


def test_every_refusal_looks_the_same(session):
    got = [
        session.ask("User_2", rights.HANDLE, "no such case", "R07 đạt không?"),
        session.ask("User_77", rights.HANDLE, "C1", "R07 đạt không?"),
        session.ask("User_4", rights.HANDLE, "C1", "R07 đạt không?"),
        session.ask("User_3", rights.AUDIT, "C1", "R07 đạt không?"),
        session.ask("User_9", rights.AUDIT, "no such case", "R07 đạt không?"),
    ]
    assert got == [{"text": [service.REFUSED]}] * 5


def test_questions_get_checked_answers(session):
    why = session.ask("User_3", rights.HANDLE, "C1", "Vì sao R07 như vậy?")
    assert why["rule"] == "R07" and why["intent"] == ask.WHY and len(why["text"]) > 2
    assert "problems" not in why
    whole = session.ask("User_9", rights.AUDIT, "C1", "Hồ sơ này có vấn đề gì, xem gì trước?")
    assert whole["intent"] == ask.OVERVIEW and whole["text"][0].startswith("22 kiểm tra")
    back = session.ask("User_3", rights.HANDLE, "C1", "Đã gửi chưa?")
    assert "R07" in back["text"][0] and "packet" not in back
    assert session.ask("User_3", rights.HANDLE, "C1", "Ai đã duyệt?")["text"] == [service.OFF_TOPIC]


def test_the_policy_decides_whether_a_model_is_called(desk, tmp_path, rows):
    sent = []

    def send(body):
        sent.append(body)
        return {"content": None, "input": 1, "output": 1, "ms": 1}

    client = llm.Client(tmp_path / "cache", True, 5, send)
    ledger = service.Ledger(tmp_path / "a.jsonl")
    closed = service.Session(desk, {"C1": rows}, ledger, client)
    closed.ask("User_3", rights.HANDLE, "C1", "Vì sao R07?")
    assert not sent
    open_policy = rights.approve(replace(desk.policy, external=True))
    opened = service.Desk(open_policy, desk.model, desk.release)
    got = service.Session(opened, {"C1": rows}, ledger, client)
    text = got.ask("User_3", rights.HANDLE, "C1", "Vì sao R07?")["text"]
    assert len(sent) == 1 and text[0].startswith("R07")
    assert not any(i in json.dumps(sent) for i in ("Application_1", "User_3", "E4"))


@pytest.fixture
def log(session):
    for person, purpose in (("User_2", rights.HANDLE), ("User_3", rights.AUDIT), ("User_9", rights.AUDIT)):
        session.ask(person, purpose, "C1", "Vì sao R07?")
    return session.ledger.lines()


def problems(lines, session):
    now = session.desk.policy
    got = service.audit(lines, {rights.version(now): now}, session.cases)
    return {k for k in service.PROBLEMS if got[k]}


def test_the_access_log_passes_its_own_rules(session, log):
    assert len({x["request"] for x in log}) == 3 and problems(log, session) == set()


def test_edits_and_deletions_break_the_chain(session, log):
    assert problems(log[:3] + log[4:], session) >= {"chain"}
    assert problems([{**log[0], "person": "User_9"}, *log[1:]], session) >= {"chain"}


@pytest.mark.parametrize("name", study.BREACHES)
def test_breaches_show_even_when_the_hashes_are_recomputed(session, log, name):
    session.ask("User_77", rights.HANDLE, "C1", "R07?")  # one refusal to abuse
    alter, part = study.BREACHES[name]
    assert part in problems(alter(session.ledger.lines(), "User_4"), session)


def test_an_old_decision_is_replayed_under_the_policy_of_its_time(session, log):
    old = session.desk.policy
    new = rights.approve(replace(old, revoked=frozenset({"User_2"})))
    both = {rights.version(p): p for p in (old, new)}
    assert not any(service.audit(log, both, session.cases)[k] for k in service.PROBLEMS)
    unknown = service.audit(log, {rights.version(new): new}, session.cases)
    assert unknown["decisions"]  # a grant under a policy nobody kept


def test_a_line_separator_in_a_name_does_not_break_the_ledger(session):
    session.ask("User\u2028_2", rights.HANDLE, "C1\u0085", "R07?")
    again = service.Ledger(session.ledger.path)
    assert len(again.lines()) == 3 and problems(again.lines(), session) == set()


def test_a_line_that_reads_differently_to_people_is_refused(session, log):
    path = session.ledger.path
    path.write_text(
        path.read_text(encoding="utf-8").replace('"case"', '"person": "User_4", "case"', 1), "utf-8"
    )
    with pytest.raises(ValueError, match="line 1"):
        session.ledger.lines()


def test_a_ledger_continues_after_a_restart(session, log):
    again = service.Ledger(session.ledger.path)
    service.Session(session.desk, session.cases, again).ask("User_2", rights.HANDLE, "C1", "R07?")
    assert problems(again.lines(), session) == set() and len(again.lines()) > len(log)
    assert all(r[RES] for r in loan())
