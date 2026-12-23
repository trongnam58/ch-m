"""Counting: what makes a note wrong, and that v9.0 is only read."""

from collections import Counter

import numpy as np

from openlaw import layer, measure, questions
from v90 import facts
from v90.logic.assumptions import NO, OFF, UNK, YES
from v90.tests.conftest import flat_gate

BOOK = questions.load()
SAME, TURNS, BAD = {(): YES, ("Q1",): YES}, {(): NO, ("Q1",): YES}, {(): NO, ("Q1",): NO}


def tally(y, said, status, truth, asked=()):
    count = Counter()
    measure._tally(count, y, said, layer.Note(status, asked) if status else None, truth, 2)
    return count


def test_a_note_is_wrong_when_the_clean_log_gives_another_status():
    assert tally(YES, YES, layer.HOLDS, SAME)["HOLDS wrong"] == 0
    assert tally(NO, YES, layer.HOLDS, TURNS)["HOLDS wrong"] == 2
    assert tally(YES, NO, layer.LOG_ONLY, SAME)["LOG_ONLY wrong"] == 2
    assert tally(NO, NO, layer.LOG_ONLY, BAD)["LOG_ONLY wrong"] == 0
    right = tally(NO, NO, layer.DEPENDS, TURNS, ("Q1",))
    assert right["DEPENDS wrong"] == right["named wrong"] == 0
    assert tally(NO, NO, layer.DEPENDS, TURNS, ("Q3",))["named wrong"] == 2


def test_an_error_of_v90_is_not_blamed_on_the_note():
    inherited = tally(NO, YES, layer.HOLDS, TURNS)
    assert (inherited["HOLDS wrong"], inherited["HOLDS added"]) == (2, 0)
    own = tally(YES, YES, layer.HOLDS, {(): YES, ("Q1",): NO})
    assert (own["HOLDS wrong"], own["HOLDS added"]) == (2, 2)


def test_pairs_follow_the_published_convention():
    assert tally(OFF, YES, None, SAME)["pairs"] == 0
    silent = tally(YES, UNK, None, SAME)
    assert (silent["pairs"], silent["concluded"], silent["notes"]) == (2, 0, 0)
    # "Does not apply" is nearly always right and would flatter the notes.
    assert not any(v for k, v in tally(YES, OFF, layer.HOLDS, SAME).items() if k != "pairs")
    assert tally(YES, YES, None, SAME)["no note"] == 2


def test_an_unseen_note_claims_nothing():
    count = tally(NO, YES, layer.UNSEEN, TURNS)
    assert count["UNSEEN"] == 2 and not sum(v for k, v in count.items() if k.endswith(" wrong"))


def test_a_small_cohort_is_counted_once_per_view(world):
    s = measure.Setting(world, BOOK, [flat_gate(0.3)])
    parts = [measure._shard((s, "clean", i, 2)) for i in range(2)]
    whole = [c for p in parts for (_, scope), c in p.items() if scope == "clean"]
    assert len(whole) == len(world.base.clean)
    assert sum(c["wrong"] for c in whole) == 0 and sum(c["notes"] for c in whole) > 0
    assert sum(c["HOLDS wrong"] + c["DEPENDS wrong"] for c in whole) == 0


def test_intervals_and_order(world):
    per_case = np.zeros((4, len(measure.COUNTS)))
    per_case[:, measure.COUNTS.index("notes")] = per_case[:, measure.COUNTS.index("HOLDS")] = 5
    got = measure.intervals(per_case)
    assert got["HOLDS"] == [1.0, 1.0] and got["DEPENDS wrong"] is None
    found = measure.order(world, BOOK)
    assert found["asked"][-1][1] == found["pairs"] >= found["settled"]


def test_a_change_in_the_conclusions_is_noticed():
    counts = {"pairs": 3, "concluded": 2, "wrong": 0}
    published = {"methods": {"broken": {"clean": {measure.evaluate.PRIMARY: counts}}}}
    assert measure.unchanged({"scopes": {"clean": {"counts": counts}}}, published) == []
    assert measure.unchanged({"scopes": {"clean": {"counts": counts | {"wrong": 1}}}}, published) == [
        "clean wrong 1 thay vì 0"
    ]
    assert facts.ROLE in measure.SCOPE_OF
