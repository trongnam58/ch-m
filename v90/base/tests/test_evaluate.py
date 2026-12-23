"""The benchmark views, what trains the v8.9 model, and the shared measures."""

from collections import Counter

import numpy as np
import pytest

from .. import evaluate, facts


def cells(table):
    """Order-free content of a table's first version."""
    return Counter(
        {
            (table.signatures[s], table.cases[c], y, table.families[f]): int(w)
            for s, c, y, f, w in table.versions[0]
        }
    )


def test_shards_add_up_to_the_whole_benchmark(small):
    """The generator draws error rates over the cohort, so a shard must not change them."""
    parts = facts.merge([facts.table(small, "noise", i, 3) for i in range(3)])
    assert cells(parts) == cells(facts.table(small, "noise"))
    assert {f[0] for f in parts.families} == {"noise", "both"}


def test_the_release_model_never_learns_from_the_benchmark():
    families = [facts.WHOLE, facts.ROLE, ("noise", "F1"), facts.RANDOM, ("both", "F2"), facts.LIMITED]
    plan = facts.plan(families)
    used = {*plan.train, *(f for groups in plan.calibrate.values() for g in groups for f in g)}
    assert {families[i][0] for i in used} == {"clean", "random", "random_limited"}


def test_a_queue_without_information_finds_hits_pro_rata():
    hit, w = np.arange(100) < 10, np.ones(100)
    flat = evaluate.found_early(np.zeros(100), hit, w)
    assert flat == pytest.approx({"10%": 0.1, "20%": 0.2, "30%": 0.3})
    assert evaluate.found_early(-np.arange(100.0), hit, w)["10%"] == 1
    assert evaluate.found_early(np.zeros(5), np.zeros(5, bool), np.ones(5))["10%"] is None


def test_calibration_compares_stated_and_observed_frequency():
    p, w = np.r_[np.full(10, 0.25), np.full(10, 0.95)], np.ones(20)
    hit = np.r_[np.arange(10) < 5, np.ones(10, bool)]
    got = evaluate.calibration(p, hit, w)
    assert [b["observed"] for b in got["bins"]] == [0.5, 1.0]
    assert got["error"] == pytest.approx((2.5 + 0.5) / 20)


