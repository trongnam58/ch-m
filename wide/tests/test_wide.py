"""The wide run never touches D4, reuses the frozen scoring and continues after a stop."""

from concurrent.futures import Future
from typing import Self

import numpy as np
import pytest

from v90 import evaluate, external, output
from v90.core import cohort as reader
from wide import __main__ as cli
from wide import cohort, protocol, report, score

DATA = cli.EVENTS.exists() and (output.ROOT / cohort.PUBLIC).exists() and reader.DEV.exists()
needs_data = pytest.mark.skipif(not DATA, reason="the BPIC2017 files are not on this machine")


@pytest.fixture(scope="module")
def cases():
    return cohort.order(cli.EVENTS)


@needs_data
def test_the_order_is_the_one_v90_uses_and_leaves_the_reserved_cases_out(cases):
    frame, audit = reader.select(cli.EVENTS, output.ROOT / cohort.PUBLIC, "external", 40)
    assert set(frame[reader.CASE].astype(str)) == set(cases[:40])
    out = audit["reserved_excluded"] + audit["public_and_review_excluded"]
    assert len(set(cases)) == len(cases) == reader.ALL_CASES - out


@needs_data
def test_every_new_case_is_in_one_batch_and_was_not_in_the_external_run(cases):
    for part, size in (("clean", len(cases) - 1125), ("errors", cohort.ERROR_CASES)):
        first, *new = cohort.batches(cases, part)
        flat = [c for b in new for c in b]
        assert len(flat) == len(set(flat)) == size
        assert not set(flat) & set(cases[:1125]) and set(first) <= set(cases[125:1125])


@needs_data
def test_an_error_batch_stands_beside_as_many_clean_logs_as_in_the_external_run(cases):
    first, new, *_ = cohort.batches(cases, "errors")
    assert [*first, *cohort.companions(cases, first)] == cases[125:1125]
    beside = cohort.companions(cases, new)
    assert len(new) + len(beside) == 1000 and not set(beside) & set(new)


@needs_data
def test_the_repeated_error_batch_is_the_external_world_itself(cases):
    """Row numbers included: errors F1 to F9 are drawn by them."""
    first = cohort.batches(cases, "errors")[0]
    ours = cohort.world(cli.EVENTS, first, cohort.companions(cases, first))
    theirs, _ = external.load(cli.EVENTS, output.ROOT / cohort.PUBLIC)
    assert repr(ours.base.logs) == repr(theirs.base.logs)
    assert repr(ours.base.clean) == repr(theirs.base.clean)
    assert ours.base.gold == theirs.base.gold and ours.base.policy == theirs.base.policy


@needs_data
def test_a_case_that_is_not_in_the_order_is_never_read(monkeypatch):
    monkeypatch.setattr(cohort.pd, "read_parquet", lambda *a, **k: pytest.fail("events were read"))
    monkeypatch.setattr(cohort, "order", lambda path: ["a", "b"])
    with pytest.raises(ValueError, match="outside"):
        cohort.events(cli.EVENTS, ["a", "reserved"])


@needs_data
def test_a_batch_gives_the_numbers_of_the_frozen_run(cases):
    """The same twelve external cases through v90.evaluate and through this package."""
    ids = cases[125:137]
    world = cohort.world(cli.EVENTS, ids)
    got = score.batch(("clean", ids, cli.EVENTS))
    release = score.released()[0]
    tables = [
        [score.facts.table(world, s, 0, 1, old=o) for s in score.SITUATIONS["clean"]] for o in (False, True)
    ]
    new, before = (score.facts.merge(t) for t in tables)
    rows = evaluate.score(new, release.columns, [score.learned(release)])
    assert before.cases == new.cases
    clean = rows.family == new.families.index(("clean", "whole"))
    said = rows.says[clean, 1 + evaluate.BUDGETS.index(evaluate.BUDGET)]
    held = (rows.y[clean] < 2) & (said < 2)
    arm = evaluate.ARMS.index(evaluate.PRIMARY)
    done = got["cases"][
        :, score.SCOPES["clean"].index("clean"), 0, arm, list(evaluate.COUNTS).index("concluded")
    ]
    assert done.sum() == rows.weight[clean][held].sum() > 0
    assert np.array_equal(got["rules"].sum(0), got["cases"][:, :, 0].sum(0))


def test_intervals_equal_the_frozen_ones(monkeypatch):
    rng = np.random.default_rng(1)
    x = rng.integers(0, 5, (30, len(evaluate.ARMS), len(evaluate.COUNTS)))
    x[3] = 0
    monkeypatch.setattr(score, "CHUNK", 7)
    ours, theirs = score.intervals(x), evaluate.intervals(x)
    assert ours.keys() == theirs.keys()
    for arm, rates in theirs.items():
        for rate, span in rates.items():
            assert ours[arm][rate] == (span if span is None else pytest.approx(span, abs=1e-12))


class Inline:
    """Runs a job at once, in this process."""

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def submit(self, call, job: tuple) -> Future:
        done = Future()
        try:
            done.set_result(call(job))
        except MemoryError as error:
            done.set_exception(error)
        return done


def fake(part, n, value=1):
    size = (n, len(score.SCOPES[part]), 2, len(evaluate.ARMS), len(evaluate.COUNTS))
    cases = np.full(size, value, np.int32)
    return {"cases": cases, "rules": np.ones((len(score.SCORED), *size[1:2], *size[3:]), np.int64)}


@pytest.fixture
def small_run(tmp_path, monkeypatch):
    done = []

    def batch(job):
        done.append(job[1])
        return fake(job[0], len(job[1]))

    monkeypatch.setattr(cli, "RESULTS", tmp_path)
    monkeypatch.setattr(cli, "pins", lambda: {"code": "a"})
    monkeypatch.setattr(cli, "pool", lambda workers: Inline())
    monkeypatch.setattr(score, "batch", batch)
    monkeypatch.setattr(cohort, "order", lambda path: [])
    monkeypatch.setattr(cohort, "batches", lambda cases, part: [["x"], ["a", "b"], ["c"]])
    monkeypatch.setattr(protocol, "differs", lambda part, got: [])
    return done


@pytest.mark.parametrize("part", ["clean", "errors"])
def test_a_run_continues_and_the_repeated_cases_are_left_out(small_run, tmp_path, part):
    cli.run(part, cli.EVENTS, 1)
    metrics = output.read_json(tmp_path / part / "metrics.json")
    assert metrics["audit"]["cases"] == 3
    assert "không phải kiểm chứng độc lập" in (tmp_path / part / "REPORT.md").read_text(encoding="utf-8")
    (tmp_path / part / "batch-002.npz").unlink()
    small_run.clear()
    cli.run(part, cli.EVENTS, 1)
    assert small_run == [["c"]]


def test_one_failed_batch_does_not_lose_the_others(small_run, tmp_path, monkeypatch):
    good = score.batch

    def batch(job):
        if job[1] == ["a", "b"]:
            raise MemoryError
        return good(job)

    monkeypatch.setattr(score, "batch", batch)
    with pytest.raises(MemoryError):
        cli.run("clean", cli.EVENTS, 1)
    assert [p.name for p in sorted((tmp_path / "clean").glob("*.npz"))] == ["batch-000.npz", "batch-002.npz"]


def test_other_code_cannot_continue_a_run(small_run, monkeypatch):
    cli.run("clean", cli.EVENTS, 1)
    monkeypatch.setattr(cli, "pins", lambda: {"code": "b"})
    with pytest.raises(SystemExit):
        cli.run("clean", cli.EVENTS, 1)


def test_a_machine_that_does_not_repeat_the_external_numbers_stops(small_run, tmp_path, monkeypatch):
    monkeypatch.setattr(protocol, "differs", lambda part, got: ["clean pairs"])
    with pytest.raises(SystemExit, match="clean pairs"):
        cli.run("clean", cli.EVENTS, 1)
    assert not (tmp_path / "clean" / "metrics.json").exists()
    assert not list((tmp_path / "clean").glob("*.npz"))


@pytest.mark.parametrize("part", ["clean", "errors"])
def test_repeated_counts_are_compared_with_the_published_ones(part):
    counts = np.zeros((1, len(score.SCOPES[part]), 2, len(evaluate.ARMS), len(evaluate.COUNTS)), int)
    names = list(evaluate.COUNTS)
    for (scope, group, arm), expected in protocol.PUBLISHED[part].items():
        at = (0, score.SCOPES[part].index(scope), group, evaluate.ARMS.index(arm))
        for name, value in zip(("pairs", "concluded", "wrong"), expected, strict=True):
            counts[(*at, names.index(name))] = value
    assert protocol.differs(part, {"cases": counts}) == []
    counts[0, 0, 0, evaluate.ARMS.index("v89"), names.index("wrong")] += 1  # clean, or F1 to F9
    assert len(protocol.differs(part, {"cases": counts})) == 1


def test_the_report_lists_rules_never_broken_in_dev():
    text = report.markdown(score.metrics("clean", [fake("clean", 4)], frozenset({"R05"})))
    assert "| R05 | có |" in text and "| R01 | chưa |" in text
