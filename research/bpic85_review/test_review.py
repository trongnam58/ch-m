"""Small regression tests. No dev files, remote services or credentials required."""

from collections import Counter
from dataclasses import replace

import pytest

from research.bpic85_review import diagnostics, replay, schedule, study
from v55 import policy
from v85 import patterns


def record(d, citation="a", flagged=False):
    return {
        "decisions": {"R": d},
        "details": {"R": {"citations": [[citation]]}},
        "pending": {"R": {"trace_flag": flagged}} if d == policy.UNK else {},
    }


def test_recovery_needs_the_original_witness():
    clean, masked = record(policy.YES), record(policy.UNK)
    ref = {"R": policy.YES}
    wrong = replay.compare(clean, masked, record(policy.YES, "b"), ref)
    assert wrong["labels_back"] == 1 and wrong["recovered"] == 0
    assert replay.compare(clean, masked, clean, ref)["recovered"] == 1
    assert replay.compare(clean, masked, masked, ref)["recovered"] == 0
    assert replay.compare(clean, clean, clean, ref)["recovered"] == 0
    assert replay.compare(clean, clean, masked, ref)["regressions"] == 1
    assert replay.compare(clean, clean, record(policy.NO), ref)["new_errors"] == 1


def test_lost_flag_is_not_a_decision():
    clean, missing = record(policy.UNK, flagged=True), record(policy.UNK)
    stats = replay.compare(clean, missing, clean, {"R": policy.NO})
    assert stats["flags_back"] == 1 and stats["recovered"] == 0
    inactive = record("INACTIVE")
    back = replay.compare(clean, inactive, clean, {"R": policy.NO})
    assert back["pending_reduction"] == -1
    assert back["pending_restored"] == back["queue_fit"] == 1
    assert back["excess_added"] == 0
    assert replay.compare(clean, clean, missing, {"R": policy.NO})["screen_net"] == -1


def test_no_data_from_validation_cases_or_block_masks_in_fit():
    shape = (False, True, True, False, False, True)

    def outcomes(v):
        return {s: Counter(recovered=v) for s in replay.SOURCES}

    train = replay.Trial(0, ("event", 1, 20), "x", shape, Counter(), outcomes(2))
    dev = replace(train, fold=1, outcomes=outcomes(99))
    blocked = replace(train, block=("source", 1, 20), outcomes=outcomes(80))
    m = study.fit([train, dev, blocked], 1)
    assert m("origin", shape) == m("work", ()) == m("follow", (True,)) == 2


def test_gaps_use_object_identity():
    from v82.samples import fixture

    rows = fixture()
    assert not replay.observe(rows)[1][0]
    assert replay.observe([e for e in rows if e["EventID"] != "o"])[1][0]


def test_catalogue_is_total_and_has_no_verdict():
    for pair in patterns.patterns():
        route = patterns.checked(diagnostics.static_route(*pair))
        assert route["status"] == "UNKNOWN" and route["source"] != "defer"


def test_aggregate_privacy_probe_only():
    for kind in ("score", "lifecycle"):
        result = diagnostics.compare_views(kind)
        assert result["same_decisions"]
        assert all(type(v) is bool for v in result.values())


def test_budget_never_buys_half_a_flag(monkeypatch):
    jobs = {("a", "R1"): {1, 2}, ("b", "R2"): {3}, ("c", "R1"): {4}}
    monkeypatch.setattr(schedule, "BUDGETS", (1, 2, 4))
    old = set()
    for budget, _, selected in schedule._nested(jobs):
        assert old <= selected and len(selected) <= budget
        assert not schedule._summarize(jobs, selected)["partly_scheduled_flags"]
        old = selected
    assert old == {1, 2, 3, 4}


def test_cost_includes_opening_the_case_once():
    jobs = {("a", "R1"): {1}, ("a", "R2"): {2}, ("b", "R2"): {3}, ("c", "R1"): {4, 5}}
    simple = schedule._summarize(jobs, {1, 3})
    target = schedule._summarize(jobs, {1, 2})
    costs = schedule._cost_sensitivity(jobs, simple, target)
    assert costs[1]["fewest_cost"] == 4
    assert costs[1]["minimum_cost"] == 3
    assert costs[2]["allocation"]["cases_with_all_flags_scheduled"] == 1


@pytest.mark.parametrize(
    "jobs", [{}, {("a", "R1"): set()}, {("a", "R1"): {1}, ("a", "R2"): {1}}]
)
def test_scheduler_rejects_invalid_disjoint_cost_assumption(jobs):
    with pytest.raises(ValueError):
        list(schedule._nested(jobs))
