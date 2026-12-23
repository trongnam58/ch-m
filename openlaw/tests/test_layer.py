"""What the layer adds to a conclusion, and what it must never do."""

from itertools import product

import pytest

from openlaw import layer, questions
from v90.core.graph import ACT, LIFE
from v90.logic.assumptions import NO, OFF, UNK, YES

MAIL, ONLINE, CALL = "O_Sent (mail and online)", "O_Sent (online only)", "W_Call after offers"
BOOK = questions.load()
NONE = frozenset()


def note(rows, known, code, said, hidden=NONE):
    return layer.qualify(BOOK, rows, hidden, known, {code: said}).get(code)


def test_a_conclusion_every_reading_shares_holds(rows, known):
    assert note(rows, known, "R07", YES) == layer.Note(layer.HOLDS, ())


def test_a_conclusion_that_turns_on_a_question_names_it(rows, known):
    aborted = [{**r, LIFE: "ate_abort"} if r[ACT] == CALL else r for r in rows]
    # Without the learned lifecycles the state is kept as recorded.
    loose = known._replace(lives=known.lives | {(CALL, "ate_abort")})
    assert note(aborted, loose, "R12", NO) == layer.Note(layer.DEPENDS, ("Q2",))


def test_what_the_other_reading_needs_may_be_withheld(rows, known):
    assert note(rows, known, "R07", YES, frozenset({ONLINE})).status == layer.UNSEEN
    assert note(rows, known, "R07", YES, frozenset({"A_Denied"})).status == layer.HOLDS


def test_a_violation_never_holds_under_every_reading(rows, known):
    """A lost record looks the same, so the log alone cannot carry that claim."""
    silent = [r for r in rows if r[ACT] != CALL]
    assert note(silent, known, "R12", NO).status == layer.LOG_ONLY


def test_more_possible_logs_than_were_tried_allow_no_reassurance(rows, known, monkeypatch):
    whole = layer.repair.worlds
    monkeypatch.setattr(layer.repair, "worlds", lambda *a: (whole(*a)[0], {("cap", "")}))
    assert note(rows, known, "R07", YES) is None
    online = [{**r, ACT: ONLINE} if r[ACT] == MAIL else r for r in rows]
    loose = known._replace(same=frozenset())
    assert note(online, loose, "R07", NO).status == layer.DEPENDS


def test_only_conclusions_on_rules_with_a_question_get_a_note(rows, known):
    assert note(rows, known, "R01", YES) is None
    assert note(rows, known, "R07", UNK) is None
    assert layer.qualify(BOOK, [], NONE, known, {"R07": OFF})["R07"].status == layer.HOLDS


@pytest.mark.parametrize("status", [layer.HOLDS, layer.DEPENDS, layer.UNSEEN, layer.LOG_ONLY])
def test_every_status_has_words_and_names_no_withheld_type(status):
    text = layer.say(BOOK, "R15", layer.Note(status, ("Q1",) if status == layer.DEPENDS else ()))
    assert text and ONLINE not in text and "O_Accepted" not in text


def test_the_status_follows_from_the_verdicts_alone():
    """Every table of two questions: holds only without a violation and without a difference."""
    combos = [(), ("Q3",), ("Q1",), ("Q1", "Q3")]
    for values in product((YES, NO, OFF, UNK), repeat=3):
        for said in (YES, NO):
            got = layer.compare(said, [dict(zip(combos, (said, *values), strict=True))])
            broken = {said == NO, *(None if v == UNK else v == NO for v in values)}
            if len(broken) > 1:
                assert got.status == layer.DEPENDS and got.questions
            else:
                assert got == layer.Note(layer.LOG_ONLY if said == NO else layer.HOLDS, ())


def test_the_first_question_is_the_one_that_settles_most():
    r12 = {(): NO, ("Q2",): YES}
    r07 = {(): NO, ("Q1",): YES}
    sure = {(): YES, ("Q1",): YES}
    assert layer.rank([r12, r12, r07, sure]) == [("Q2", 3), ("Q1", 4)]
    both = {(): NO, ("Q1",): YES, ("Q3",): OFF, ("Q1", "Q3"): OFF}
    assert layer.rank([both])[-1][1] == 1
