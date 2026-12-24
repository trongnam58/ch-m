"""Several ways to link one norm to the log are readings of one duty. Only one of them may stand."""

import pytest

from lawkg import review
from v10 import __main__ as cli
from v10 import actions, study
from v10.tests.test_flow import SEES_ALL, bench  # noqa: F401 - shared fixture
from v90.base.tests.conftest import loan

GROUP = "Art8(1).N1"
DRAFT = review.RESULTS / "draft.json"  # read before a fixture moves the folder


@pytest.fixture
def real():
    """The draft of the six clauses. Art8(1) has five ways to link one duty."""
    path = DRAFT
    if not path.is_file():
        pytest.skip("needs the saved draft of lawkg")
    return cli.extract.rechecked(cli.json.loads(path.read_text(encoding="utf-8"))["clauses"])


def rules(real, clause):
    return [r.id for r in study.compiled(real)[clause]]


def test_the_form_names_the_group_and_the_other_ways(real):
    found = study.candidates(real)
    ids = rules(real, "Art8(1)")
    assert len(ids) > 1 and all(found[i]["one of"] == ids for i in ids)
    assert "one of" not in found["Art5(1).N1.Q1"]  # another norm of another clause is no alternative


@pytest.mark.parametrize(("picked", "left"), [(0, 0), (1, 1), (2, 0), (5, 0)])
def test_exactly_one_way_stands(real, picked, left):
    ids = rules(real, "Art8(1)")
    signed = set(ids[:picked]) | {"Art5(1).N1.Q1"}
    made = study.checks(real, {}, signed, set())
    assert len([c for c in made if c.clause == "Art8(1)"]) == left
    assert [c.name for c in made if c.clause == "Art5(1)"] == ["R07"]  # a parallel duty goes on
    open_ = study.choices(real, signed, set())
    assert [c.id for c in open_] == ([] if left else [GROUP])


def test_refusing_every_way_leaves_nothing_to_ask(real):
    assert study.choices(real, set(), set(rules(real, "Art8(1)"))) == []


def test_the_old_way_can_still_be_measured(real):
    ids = rules(real, "Art8(1)")
    assert len(study.checks(real, {}, set(ids), set(), exclusive=False)) == len(ids)


@pytest.fixture
def screen(bench, real, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cli, "_draft", lambda: {"clauses": real, "open": {}})
    bench.say("law")
    return bench


def pick(screen, real, *numbers, no=()):
    ids = rules(real, "Art8(1)")
    blank = dict.fromkeys(ids, "")
    screen.decide(**blank | {ids[i]: "có" for i in numbers} | {ids[i]: "không" for i in no})


def asks(lines):
    return [x for x in lines if GROUP in x and "loại trừ nhau" in x]


@pytest.mark.parametrize("numbers", [(), (0, 2), (0, 1, 2, 3, 4)])
def test_one_question_and_the_rest_of_the_work_unchanged(screen, real, numbers):
    pick(screen, real, 0)
    alone = [x for x in screen.next() if "Art8(1)" not in x]
    pick(screen, real, *numbers)
    lines = screen.next()
    assert len(asks(lines)) == 1
    assert [x for x in lines if "Art8(1)" not in x] == alone


def test_choosing_withdrawing_and_a_changed_text(screen, real, monkeypatch):
    pick(screen, real, 0, no=(1, 2, 3, 4))
    assert not asks(screen.next())
    pick(screen, real, 0)  # the others left blank: one is chosen all the same
    assert not asks(screen.next())
    pick(screen, real)
    assert len(asks(screen.next())) == 1
    pick(screen, real, 0)
    monkeypatch.setattr(study, "law_mark", lambda clause: "another text")
    screen.say("law")
    assert len(asks(screen.next())) == 1  # the approval was for the old text


def test_nobody_is_asked_while_the_form_is_untouched_or_the_loan_calls_for_nothing(screen, real):
    assert not asks(screen.next())  # no reviewer yet: v9.0 goes on as before
    pick(screen, real)
    screen.case([r for r in loan() if r["concept:name"] not in ("O_Accepted", "A_Accepted")])
    assert not asks(screen.next())


def test_the_question_is_the_same_for_whoever_may_not_see_the_trigger(screen, real, world):
    pick(screen, real)
    for rows in (loan(), [r for r in loan() if r["concept:name"] != "O_Accepted"]):
        screen.case(rows)
        assert all(actions.ROUTE not in x for x in asks(screen.next(who=SEES_ALL)))
