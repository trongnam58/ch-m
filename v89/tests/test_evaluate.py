"""Counting on a synthetic cohort, where the right totals are known."""

from collections import Counter
from itertools import permutations

import numpy as np
import pytest

from .. import evaluate, facts, gate, output, protocol, report
from .conftest import flat_gate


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


@pytest.fixture(scope="module")
def measured(small):
    return evaluate.run(small, 1, flat_gate(0.3))[0]


def test_releasing_everything_is_the_sql_baseline(measured):
    for scope, arms in measured["methods"].items():
        ours, sql = arms[evaluate.PRIMARY], arms["sql"]
        assert [ours[k] for k in evaluate.COUNTS[:8]] == [sql[k] for k in evaluate.COUNTS[:8]], scope
        assert 0 < arms["v88"]["concluded"] <= sql["concluded"]
    clean = measured["methods"]["clean"]["sql"]
    assert clean["coverage"] == 1 and clean["wrong"] == 0 and clean["violations"] > 0
    assert measured["methods"]["common"]["sql"]["wrong"] > 0


def test_simple_rights_baselines_only_drop_conclusions(measured):
    for arms in measured["methods"].values():
        counts = [arms[a]["concluded"] for a in ("sql", "rights", "rights_checked")]
        assert counts == sorted(counts, reverse=True)
    whole = measured["methods"]["common"]
    assert whole["rights"]["concluded"] == whole["sql"]["concluded"]


def test_studies_and_hypotheses_cover_every_claim(measured, tmp_path):
    s = measured["studies"]
    assert s["leaks"]["answers changed"] == 0 < s["leaks"]["rewrites"]
    assert s["retrieval"]["equal"] == s["retrieval"]["queries"] and not s["retrieval"]["early forbidden"]
    assert s["wording"]["template refused"] == s["wording"]["rewording refused"] == 0
    checks = {c["key"]: c["passed"] for c in measured["preregistered"]["checks"]}
    assert list(checks) == [h[0] for h in protocol.HYPOTHESES] and checks["H5"]
    leaked = {**s, "leaks": {**s["leaks"], "answers changed": 1}}
    again = {c["key"]: c["passed"] for c in protocol.judge({**measured, "studies": leaked})}
    assert not again["H5"]


def with_values(metrics, part, key, changed, scopes=None):
    """`metrics` with some values of one arm or comparison replaced."""
    old = metrics[part]
    new = {s: {**old[s], key: {**old[s][key], **changed}} for s in scopes or old}
    return {**metrics, part: {**old, **new}}


def passed(metrics, key):
    return {c["key"]: c["passed"] for c in protocol.judge(metrics)}[key]


def test_the_risk_hypothesis_needs_the_upper_bound_on_every_statement(measured):
    def bounded(high, scopes=None):
        return with_values(measured, "intervals", protocol.OURS, {"statement_risk": [0, high]}, scopes)

    assert passed(bounded(0.01), "H2") and not passed(bounded(0.0101), "H2")
    good = bounded(0.001)
    one_bad = with_values(good, "intervals", protocol.OURS, {"statement_risk": [0, 0.02]}, ["rights_common"])
    assert not passed(one_bad, "H2")


def test_finding_more_violations_may_not_cost_precision(measured):
    def gained(recall, precision):
        ours = {"found": [recall, 0.3], "found_precision": [precision, 0.0]}
        return with_values(measured, "intervals", f"{protocol.OURS} - v88", ours)

    assert passed(gained(-0.02, -0.05), "H10")
    assert not passed(gained(-0.021, 0), "H10") and not passed(gained(0.1, -0.051), "H10")


def test_finding_most_violations_early_and_beating_a_simple_order_are_two_claims(measured):
    def queues(ours, simple, scopes=tuple(measured["open"])):
        new = {"queue": {"20%": ours}, "queue_simple": {"20%": simple}}
        return {**measured, "open": {s: {**o, **(new if s in scopes else {})} for s, o in good.items()}}

    good = {
        s: {**o, "queue": {"20%": 0.8}, "queue_simple": {"20%": 0.7}} for s, o in measured["open"].items()
    }
    assert passed(queues(0.7, 0.6), "H9a") and passed(queues(0.7, 0.6), "H9b")
    assert not passed(queues(0.69, 0.6, ["extended"]), "H9a")
    assert not passed(queues(0.8, 0.8, ["extended"]), "H9b") and passed(queues(0.8, 0.8), "H9a")
    assert not passed(queues(None, None, ["rights"]), "H9a") and not passed(
        queues(None, None, ["rights"]), "H9b"
    )


def test_statement_risk_counts_every_released_statement():
    row = dict.fromkeys(evaluate.COUNTS, 0) | {"concluded": 90, "wrong": 1, "spurious": 2}
    row |= {"inactive_claimed": 8, "inactive_wrong": 3}
    got = evaluate._summary([row[k] for k in evaluate.COUNTS])
    assert got["statement_risk"] == pytest.approx(6 / 100) and got["risk"] == pytest.approx(1 / 90)


def test_error_families_are_listed_by_the_rate_the_target_is_set_on():
    families = {
        "noise/F10": {protocol.OURS: {"risk": 0.02, "statement_risk": 0.009}},
        "both/F7": {protocol.OURS: {"risk": 0.002, "statement_risk": 0.0104}},
        "noise/F3": {protocol.OURS: {"risk": None, "statement_risk": None}},
    }
    assert report._above({"families": families}) == "F7 thiếu quyền 1,04%"


def test_results_are_saved_rendered_and_guarded(measured, tmp_path, monkeypatch):
    metrics = {**measured, "audit": {**measured["audit"], "split": "dev"}}
    output.save(metrics, tmp_path, output.code_digest(), flat_gate(0.3))
    text = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "None" not in text and "nan" not in text and "H10" in text
    assert output.problems(tmp_path) == []
    model = (tmp_path / output.MODEL).read_text(encoding="utf-8")
    assert gate.load(model).cuts == flat_gate(0.3).cuts
    (tmp_path / output.MODEL).write_text(model + " ", encoding="utf-8")
    assert output.problems(tmp_path) == ["changed model.json"]
    monkeypatch.setattr(output, "code_digest", lambda: "other")
    assert len(output.problems(tmp_path)) == 2
    assert output.problems(tmp_path / "missing")


def test_intervals_of_equal_arms_differ_by_nothing():
    rng = np.random.default_rng(3)
    one = rng.integers(1, 9, (40, 1, len(evaluate.COUNTS))).astype(float)
    got = evaluate.intervals(np.repeat(one, len(evaluate.ARMS), axis=1))
    assert got[f"{evaluate.PRIMARY} - v88"]["coverage"] == [0.0, 0.0]
    low, high = got["sql"]["coverage"]
    assert low < one[:, 0, 1].sum() / one[:, 0, 0].sum() < high


def test_a_scope_ignores_cases_it_never_measured():
    counts = np.ones((30, len(evaluate.ARMS), len(evaluate.COUNTS)))
    padded = np.concatenate([counts, np.zeros((500, *counts.shape[1:]))])
    assert evaluate.intervals(padded) == evaluate.intervals(counts)


def test_a_queue_without_information_finds_hits_pro_rata():
    hit, w = np.arange(100) < 10, np.ones(100)
    flat = evaluate.found_early(np.zeros(100), hit, w)
    assert flat == pytest.approx({"10%": 0.1, "20%": 0.2, "30%": 0.3})
    assert evaluate.found_early(-np.arange(100.0), hit, w)["10%"] == 1
    assert evaluate.found_early(np.zeros(5), np.zeros(5, bool), np.ones(5))["10%"] is None


def test_no_order_of_whole_groups_beats_ranking_them_by_their_own_rate():
    rng = np.random.default_rng(5)
    group, w = rng.integers(0, 4, 200), rng.integers(1, 5, 200).astype(float)
    hit = rng.random(200) < np.array([0.05, 0.6, 0.2, 0.4])[group]
    best = evaluate.found_early(evaluate.group_rate(group, hit, w), hit, w)
    for order in permutations(range(4)):
        other = evaluate.found_early(np.array(order, float)[group], hit, w)
        assert all(best[q] >= other[q] - 1e-12 for q in best)


def test_calibration_compares_stated_and_observed_frequency():
    p, w = np.r_[np.full(10, 0.25), np.full(10, 0.95)], np.ones(20)
    hit = np.r_[np.arange(10) < 5, np.ones(10, bool)]
    got = evaluate.calibration(p, hit, w)
    assert [b["observed"] for b in got["bins"]] == [0.5, 1.0]
    assert got["error"] == pytest.approx((2.5 + 0.5) / 20)


def test_changed_published_numbers_stop_the_run(measured):
    with pytest.raises(ValueError, match="Published v8.8 numbers changed"):
        evaluate.frozen_check(measured)
