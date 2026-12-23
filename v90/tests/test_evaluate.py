"""Counting on a synthetic cohort, where the right totals are known."""

import numpy as np
import pytest

from v90.base import rights
from v90.base.gate import LABELS
from v90.base.tests.conftest import flat_gate as flat_gate89
from v90.logic.assumptions import NO, OFF, YES

from .. import evaluate, facts, judge, output, plant, protocol, report
from .conftest import flat_gate


def cell(name, say, verdict):
    return bool(evaluate.COUNTS[name][say, LABELS.index(verdict)])


def test_each_statement_is_counted_once_and_rightly():
    wrong = lambda say, v: cell("wrong", say, v)  # noqa: E731
    assert wrong(evaluate.SATISFIED, NO) and wrong(evaluate.VIOLATED, YES)
    assert wrong(evaluate.BREACH, YES) and wrong(evaluate.NO_BREACH, NO)
    assert not wrong(evaluate.NO_BREACH, YES) and not cell("spurious", evaluate.NO_BREACH, OFF)
    assert cell("spurious", evaluate.BREACH, OFF) and cell("missed", evaluate.INACTIVE, NO)
    assert cell("soothed", evaluate.LEAN_YES, NO) and not cell("concluded", evaluate.LEAN_YES, NO)
    c = evaluate.COUNTS
    assert not (c["claimed_right"] & ~c["claimed"]).any() and not (c["wrong"] & ~c["concluded"]).any()


@pytest.fixture(scope="module")
def measured(world):
    return evaluate.run(world, 3, flat_gate(0.3, {"R21"}), flat_gate89(0.3))[0]


def test_both_systems_judge_the_same_views(measured):
    for scopes in measured["methods"].values():
        for arms in scopes.values():
            for name in ("pairs", "violations", "inactive_pairs"):
                assert len({r[name] for r in arms.values()}) == 1


def test_the_report_shows_every_hypothesis_and_table(measured, tmp_path):
    checks = {c["key"]: c["passed"] for c in measured["preregistered"]["checks"]}
    assert list(checks) == [h[0] for h in protocol.HYPOTHESES] and checks["H9"]
    report.write({**measured, "audit": {**measured["audit"], "split": "dev"}}, tmp_path)
    text = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert all(f"| {k} |" in text for k in checks) and "None" not in text and "nan" not in text
    assert (tmp_path / "coverage.png").stat().st_size > 10_000


def test_the_breach_answer_only_adds(measured):
    for arms in measured["methods"]["all"].values():
        assert arms[evaluate.BIT]["concluded"] >= arms[evaluate.PRIMARY]["concluded"]
    whole = measured["methods"]["all"]["common"]
    assert whole[evaluate.BIT] == whole[evaluate.PRIMARY]


def test_hidden_events_never_reach_an_answer(measured):
    assert measured["studies"]["leaks"]["answers changed"] == 0 < measured["studies"]["leaks"]["rewrites"]


@pytest.fixture(scope="module")
def planted(world):
    return facts.table(world, "plant")


def test_planted_logs_are_violations_and_never_measure_the_natural_scopes(planted):
    table = planted
    assert table.families and all(f[0] == "plant" for f in table.families)
    assert set(np.concatenate([v[:, 2] for v in table.versions])) == {LABELS.index(NO)}
    assert {f[1].split("|")[1] for f in table.families} <= set(plant.MECHANISMS)


def test_planted_weight_follows_what_the_sound_cases_cannot_exclude(world, planted):
    table = facts.merge([*(facts.table(world, s) for s in ("clean", *facts.TRAINING)), planted])
    cells, rule = table.versions[0], evaluate._rules(table.signatures)
    mass = facts.masses(cells, rule, table.families)
    planted = np.array([f[0] == "plant" for f in table.families])[cells[:, 3]]
    assert mass[~planted].sum() == pytest.approx(len(facts.NATURAL))
    assert 0 < mass[planted].sum() < mass[~planted].sum()
    assert facts.broken(cells, rule, table.families) == {"R21"}


def test_published_numbers_of_the_older_version_are_pinned():
    names = ("pairs", "concluded", "wrong")
    good = {s: {"v89": dict(zip(names, x, strict=True))} for s, x in evaluate.FROZEN.items()}
    evaluate.frozen_check({"methods": {"all": good}})
    bad = {**good, "clean": {"v89": {"pairs": 1708, "concluded": 1701, "wrong": 0}}}
    with pytest.raises(ValueError):
        evaluate.frozen_check({"methods": {"all": bad}})


def test_the_benchmark_and_the_measured_outages_never_train(world):
    assert not {f[0] for f in facts.NATURAL} & {"noise", "both", "lost"}
    names = {f[0] for groups in facts.CALIBRATE.values() for g in groups for f in g}
    assert not names & {"noise", "both", "lost", "plant"}


def test_the_measured_findings_are_the_ones_the_desk_gives(world):
    """Evaluation shortens the dependencies for speed. That must not change a finding."""
    look, model = facts._Judge(world), next(iter(world.base.models.values()))[0]
    for i, v in enumerate(facts.views(world.base, "random_limited", sorted(world.base.clean))):
        if i % 5:
            continue
        hidden = rights.hidden(v.access, world.base.policy.vocabulary)
        measured, same = look(v.case, v.rows, hidden, [0, 0])
        found = judge.judge(judge.mend(v.rows, hidden, world.known[v.case][0]), model)
        assert measured == same == {k: judge.signature(f) for k, f in found.items()}


def test_results_are_saved_and_guarded(measured, tmp_path, monkeypatch):
    metrics = {**measured, "audit": {**measured["audit"], "split": "dev"}}
    output.save(metrics, tmp_path, output.code_digest(), flat_gate(0.3))
    assert output.problems(tmp_path) == []
    model = (tmp_path / output.MODEL).read_text(encoding="utf-8")
    (tmp_path / output.MODEL).write_text(model + " ", encoding="utf-8", newline="\n")
    assert output.problems(tmp_path) == ["changed model.json"]
    monkeypatch.setattr(output, "code_digest", lambda: "other")
    assert len(output.problems(tmp_path)) == 2


def test_intervals_of_equal_arms_differ_by_nothing():
    one = np.random.default_rng(3).integers(1, 9, (40, 1, len(evaluate.COUNTS))).astype(float)
    got = evaluate.intervals(np.repeat(one, len(evaluate.ARMS), axis=1))
    pairs = [v for k, v in got.items() if " - " in k]
    assert pairs and all(v["coverage"] == [0.0, 0.0] for v in pairs)


def test_a_scope_ignores_cases_it_never_measured():
    counts = np.ones((30, len(evaluate.ARMS), len(evaluate.COUNTS)))
    padded = np.concatenate([counts, np.zeros((500, *counts.shape[1:]))])
    assert evaluate.intervals(padded) == evaluate.intervals(counts)
