from collections import Counter

import pytest

from research.sensitivity import measure as m
from v90.logic.assumptions import NO, OFF, UNK, YES


def test_a_reading_moves_a_pair_only_when_it_makes_or_removes_a_violation():
    assert m.moved({(): YES, ("Q1",): NO}) and m.moved({(): NO, ("Q3",): OFF})
    assert not m.moved({(): YES, ("Q3",): OFF})
    assert not m.moved({(): YES})


@pytest.mark.parametrize(
    "reading, evidence, want", [(0, 0, "neither"), (1, 0, "reading"), (0, 1, "evidence"), (1, 1, "both")]
)
def test_the_two_causes_are_crossed(reading, evidence, want):
    assert m.cell(bool(reading), bool(evidence)) == want


def test_silence_is_not_an_error():
    assert [m.said_as(x, NO) for x in (UNK, NO, YES, OFF)] == ["silent", "right", "wrong", "wrong"]


def test_every_pair_is_in_one_cell_and_cases_are_drawn_whole():
    counts = {
        ("a", "clean", "R07"): Counter(pairs=2, neither=1, reading=1),
        ("b", "clean", "R07"): Counter(pairs=2, neither=2),
        ("b", "rights", "R07"): Counter(pairs=1, both=1),
    }
    assert m.add(counts, 1)["clean"] == Counter(pairs=4, neither=3, reading=1)
    low, high = m.intervals(counts, "clean")["reading"]
    assert low == 0 and high == 0.5


def test_the_order_matters_only_for_an_event_without_a_time():
    rows = [{m.ACT: m.ONLINE, m.TIME: None}, {m.ACT: m.ACCEPTED, m.TIME: "2016-01-01T00:00:00Z"}]
    assert m._pair_matters(rows)
    assert not m._pair_matters([r | {m.TIME: "2016-01-01T00:00:00Z"} for r in rows])
    assert not m._pair_matters(rows[:1])
