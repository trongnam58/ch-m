"""The extra line on an answer: beside it, from the asker's own view, and off by default."""

import copy

import pytest

from openlaw import desk as beside
from openlaw import questions
from v90 import service
from v90.base import rights
from v90.base import service as service89
from v90.base.tests.conftest import loan
from v90.logic import invariants
from v90.tests.conftest import flat_gate

BOOK = questions.load()
MODEL = invariants.mine([invariants.profile(loan())] * 6)


@pytest.fixture
def session(policy, known, rows, tmp_path):
    def make(cut=0.3, cases=None):
        n = len(list(tmp_path.iterdir()))
        desk = service.Desk(policy, MODEL, flat_gate(cut), known)
        return service.Session(desk, cases or {"C1": rows}, service89.Ledger(tmp_path / f"{n}.jsonl"))

    return make


def ask(s, question="R07 đạt không?", case="C1", person="User_3"):
    return beside.ask(s, BOOK, person, rights.HANDLE, case, question)


def test_the_answer_of_v90_stays_word_for_word(session):
    plain = session().ask("User_3", rights.HANDLE, "C1", "R07 đạt không?")
    more = ask(session())
    assert more["text"][:-1] == plain["text"] and len(more["text"]) == len(plain["text"]) + 1
    assert {k: v for k, v in more.items() if k not in ("text", "reading")} == {
        k: v for k, v in plain.items() if k != "text"
    }


def test_no_line_without_a_conclusion_a_rule_or_a_right(session):
    assert "reading" not in ask(session(cut=2.0))
    assert "reading" not in ask(session(), "R01 đạt không?")
    assert "reading" not in ask(session(), "Tổng quan hồ sơ")
    assert ask(session(), person="Nobody")["text"] == [service89.REFUSED]
    assert ask(session(), case="C2")["text"] == [service89.REFUSED]


def test_editing_what_is_withheld_never_changes_the_line(session, policy, rows):
    access = rights.decide(policy, "User_3", rights.HANDLE, rows)
    first = ask(session())
    hidden = [i for i, r in enumerate(rows) if not access.sees(r)]
    assert hidden
    for i in hidden:
        changed = copy.deepcopy(rows)
        changed[i] = {**changed[i], "OfferedAmount": 1.0, "CreditScore": 0.0, "EventID": "Z"}
        assert ask(session(cases={"C1": changed})) == first
    assert ask(session(cases={"C1": [r for r in rows if access.sees(r)]})) == first


def test_the_access_log_still_passes_its_audit(session, policy, rows):
    s = session()
    ask(s)
    found = service.audit(s.ledger.lines(), {rights.version(policy): policy}, {"C1": rows}, {})
    assert not any(found.values())


def test_v90_does_not_know_the_layer():
    from v90.output import ROOT

    assert not [p for p in (ROOT / "v90").rglob("*.py") if "openlaw" in p.read_text(encoding="utf-8")]
