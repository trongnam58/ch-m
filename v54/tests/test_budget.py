import numpy as np

from v54.budget import budgets, strata, yield_at


def test_pair_budget_preserves_denominator_even_when_labels_are_unknown():
    states = {
        "a": "UNKNOWN",
        "b": "CONFLICT",
        "c": "UNKNOWN",
        "d": "UNKNOWN",
        "e": "INACTIVE",
    }
    views = {
        "x": (
            states,
            {"a": {"priority": True}, "c": {"priority": False}},
            {"a", "b", "c"},
        )
    }
    refs = {"case": {"a": "V", "b": "U", "c": "S", "d": "V", "e": "V"}}
    counts = strata(views, {"clean": {"case": "x"}}, refs, "V")
    n, hits = yield_at(counts.sum(axis=0), 25)
    np.testing.assert_equal(n, [1, 1, 1, 1, 1])
    np.testing.assert_allclose(hits, [0.5, 1 / 3, 0.5, 1, 1])
    _, hits = yield_at(counts.sum(axis=0), 50)
    np.testing.assert_allclose(hits, [1, 2 / 3, 1, 1, 1])
    n, hits = yield_at(counts.sum(axis=0), 100)
    np.testing.assert_equal(n, [4, 4, 4, 4, 4])
    np.testing.assert_equal(hits, [2, 2, 2, 2, 2])


def test_same_case_resampled_across_scenarios_and_empty_tiers():
    data = np.zeros((1, 3, 5, 3, 2), dtype=np.int64)
    data[0, :, 0, 0, :] = [4, 1]
    data[0, :, 1, 0, :] = [4, 1]
    data[0, :, 2, 0, :] = [4, 1]
    data[0, :, 3, 0, :] = [1, 1]
    data[0, :, 3, 2, :] = [3, 0]
    data[0, :, 4] = data[0, :, 3]
    rows = budgets(data, draws=5)
    line = next(
        r
        for r in rows
        if r["scope"] == "stress" and r["method"] == "shuffle" and r["percent"] == 20
    )
    assert line["reviewed_pairs"] == 2
    assert line["expected_V"] == 0.5
    assert line["low"] == line["high"] == line["hybrid_minus_method"] == 1.5
    visits, hits = yield_at(data.sum(axis=0) * 0, 20)
    assert not np.any(visits) and not np.any(hits)
