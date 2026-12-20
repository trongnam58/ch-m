"""Checks for the offline review comparison on controlled synthetic cases."""

import json
from copy import deepcopy

import numpy as np
import pytest

from v54 import ranking as rank


def row(i, rule="R01", truth="VIOLATION", **extra):
    item = {
        "case_key": f"case-{i}",
        "alias_key": f"trace-{i}",
        "view_key": f"view-{i}",
        "scenario": "clean",
        "rule": rule,
        "truth": truth,
        "state": "UNKNOWN",
        "tier": 0,
        "trace_flag": True,
        "reasons": ["no_recorded_witness"],
        "tasks": [{"event": i, "anchor": i, "context": [["online_only", i]]}],
    }
    return item | extra


def cohort():
    # One reviewable violation and one satisfaction per case; both share a tier.
    return [
        row(i, rule, truth, scenario=name)
        for i in range(10)
        for name in ("clean", "F1/10/401")
        for rule, truth in (("R01", "VIOLATION"), ("R02", "SATISFIED"))
    ]


def test_group_aliases_are_transitive_and_order_invariant():
    rows = [row(0), row(1, alias_key="trace-0"), row(1, scenario="stress")]
    rows += [row(2, alias_key="trace-1"), row(3)]
    assignment, n = rank._groups(rows)
    assert n == 2
    assert assignment["case-0"] == assignment["case-1"] == assignment["case-2"]
    assert assignment["case-3"] != assignment["case-0"]
    assert rank._groups(rows[::-1]) == (assignment, n)
    with pytest.raises(ValueError, match="independent groups"):
        rank.evaluate(rows[:-1])


def test_features_ignore_labels_ids_positions_faults_and_rates():
    other = row(999, truth="SATISFIED", scenario="F9/50/403", rate=50)
    other["tasks"][0].update(lookup="other", target="other")
    assert rank._features(other) == rank._features(row(1, rate=10))
    assert rank._features(other) != rank._features(row(1, tier=2))


def test_held_fold_labels_cannot_change_its_scores():
    rows = cohort()
    assignment, _ = rank._groups(rows)
    y = np.array([rank.LABELS[r["truth"]] for r in rows])
    fold, scores, _ = rank._oof(rows, assignment, y)
    held = fold == 0
    y[held] = -1
    _, after, _ = rank._oof(rows, assignment, y)
    np.testing.assert_array_equal(after[held], scores[held])
    assert np.ptp(scores[held]) > 0


def test_equal_budgets_recovery_and_no_effect_on_inputs():
    rows = cohort()
    before = deepcopy(rows)
    names = ["clean", "F1/10/401", "empty"]
    report = rank.evaluate(iter(rows), scenarios=names)
    assert before == rows
    assert report == rank.evaluate(rows[::-1], scenarios=names)
    json.dumps(report, allow_nan=False)
    assert report["protocol"]["stress_scenarios"] == 2
    assert report["scenarios"]["empty"]["10"]["mlp"]["recall"] is None
    assert report["stress"] == report["clean"]
    for pct in rank.BUDGETS:
        summary = report["clean"][str(pct)]
        assert summary["slots"] == 20 * pct // 100
        assert summary["context_then_trace"]["hits"] == summary["slots"] / 2
        assert summary["mlp"]["hits"] == min(summary["slots"], 10)
        assert summary["mlp_no_rule"]["hits"] == summary["slots"] / 2
        assert summary["rule_only"] == summary["logistic"] == summary["mlp"]
    assert report["clean"]["100"]["delta_hits"] == 0


def test_held_fold_cannot_train_any_control():
    rows = cohort()
    groups, _ = rank._groups(rows)
    y = np.array([rank.LABELS[r["truth"]] for r in rows])
    before = rank._oof(rows, groups, y, controls=True)
    mask = before[0] == 1
    y[mask] = 1 - y[mask]
    after = rank._oof(rows, groups, y, controls=True)
    for i in (1, 3, 4, 5):
        np.testing.assert_array_equal(after[i][mask], before[i][mask])


def test_ungraded_cases_consume_budget_and_one_class_falls_back_to_ties():
    rows = [
        row(i, rule, truth, tier=tier)
        for i in range(10)
        for rule, truth, tier in (
            ("R01", "UNKNOWN", 0),
            ("R02", "INACTIVE", 1),
            ("R03", "VIOLATION", 2),
        )
    ]
    result = rank.evaluate(rows)
    assert all(f["train_rows"] == 8 and f["constant_fallback"] for f in result["folds"])
    point = result["clean"]["50"]
    assert (point["slots"], point["positives"]) == (15, 10)
    assert point["context_then_trace"]["hits"] == 0
    assert point["mlp"]["hits"] == 5
    for r in rows:
        r["truth"] = "UNKNOWN"
    point = rank.evaluate(rows)["clean"]["100"]
    assert point["mlp"]["recall"] is None
    assert point["mlp"]["yield_per_slot"] == 0


def test_quota_conservation_and_uniform_cutoff():
    sizes = [0, 6, 3, 10, 1]
    for k in range(sum(sizes) + 1):
        slots = rank._quotas(sizes, k)
        assert sum(slots) == k
        assert all(0 <= m <= n for m, n in zip(slots, sizes))
    expected = rank._hits(
        np.array([0, -1, -1, -1, -2]), np.array([1, 1, 0, 0, 1]), [1, 2, 5]
    )
    np.testing.assert_allclose(expected, [1, 1 + 1 / 3, 3])


def test_declared_non_dev_and_non_pending_inputs_fail_closed():
    with pytest.raises(ValueError, match="Dev only"):
        rank.evaluate(cohort(), split="official")
    with pytest.raises(ValueError, match="Dev only"):
        rank.evaluate([row(0), row(1, split="heldout")])
    with pytest.raises(ValueError, match="pending"):
        rank.evaluate([row(0), row(1, state="SATISFIED")])
