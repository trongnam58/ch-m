"""Counterexamples for frozen routing and scoped proposal evaluation."""

import itertools
from unittest.mock import patch

import pytest

from v5 import neural
from v5.experiments import ranking
from v5.graph import CANCEL, CASE, CREATE, CREATED, Graph, key

from .test_loop import event


def graph(*events):
    return Graph.build(list(events), key("simulated", events))


def test_no_eligible_links():
    with pytest.raises(ValueError, match="eligible"):
        ranking.benchmark([])


def test_symbolic_filter_precedes_neural_scoring():
    first = event(CREATE, "o1", 1)
    second = event(CREATE, "o2", 2)
    q = event(CREATED, "q", 4)
    closed = event(CANCEL, "closed", 3, "o2")
    with patch.object(neural, "_score", side_effect=AssertionError("unnecessary MLP")):
        for rows, expected in [
            ([q], []),
            ([second, closed, q], []),
            ([first, second, closed, q], ["o1"]),
        ]:
            g = graph(*rows)
            a = neural.assess(g, g.one("q"))
            assert list(a.selected) == expected
            assert a.issued_by == ("symbolic" if expected else "none")
            assert a.confidence is None
            assert neural.rank(g, g.one("q")) == expected


def test_prefix_excludes_future_and_retrospective_checks_it():
    g = graph(
        event(CREATE, "o1", 1),
        event(CREATE, "o2", 2),
        event(CREATED, "q", 3),
        event(CREATED, "other", 4, "o2"),
    )
    q = g.one("q")
    before = ranking.prefix(g, q)
    past = neural.assess(before, before.one("q"))
    future = neural.assess(g, q)
    assert past.feasible == ("o2", "o1") and past.confidence is not None
    assert future.feasible == ("o1",) and future.confidence is None
    assert before.one("other") is None
    assert neural.fold(before) == neural.fold(g)


def test_route_only_uses_case_id():
    rows = [event(CREATE, "o1", 1), event(CREATE, "o2", 2), event(CREATED, "q", 3)]
    a = graph(*rows)
    b = graph(*rows, event("FUTURE", "late", 4))
    with patch.object(neural, "bundle", return_value={"cases": {key(a.case): "2"}}):
        assert neural.fold(a) == neural.fold(b) == "2"
        alias = graph(*(r | {CASE: "renamed"} for r in rows))
        assert neural.fold(alias) == "None"
    with pytest.raises(ValueError):
        neural.rank(a, a.one("q"), model_name="invalid")


def test_stable_masks_across_permutation():
    values = [
        event(CREATE, "o1", 1),
        event(CREATE, "o2", 2),
        event(CREATED, "a", 3, "o1"),
        event(CREATED, "b", 4, "o2"),
        event(CANCEL, "c", 5, "o1"),
        event(CANCEL, "d", 6, "o2"),
    ]
    g = graph(*values)
    h = graph(*reversed(values))
    masks = list(ranking.rate_masks([g], (51,)))
    assert masks == list(ranking.rate_masks([h], (51,)))
    assert [x[0] for x in masks] == [5, 10, 20, 30, 50]
    for earlier, later in itertools.pairwise(masks):
        assert earlier[2] <= later[2]


def test_no_candidates_retained_in_denominator():
    g = graph(event(CREATED, "q", 3))
    a = neural.assess(g, g.one("q"))
    counts = ranking.Tally()
    counts.add(g.case, a, "lost")
    result = counts.report()
    assert result["queries"] == 1 and result["zero"] == 1
    assert result["truth_filtered"] == 1
    assert result["methods"]["selective"]["conditional_risk"] is None
    assert result["methods"]["selective"]["coverage"] == 0
