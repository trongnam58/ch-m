"""The measurement itself: what a request gives back, what counts, and what is reserved."""

import json
from collections import Counter

import numpy as np
import pytest

from openlaw import questions
from v10 import actions, cases, protocol, report, trial
from v10.actions import FIND_RECORD, Step
from v90.base.tests.conftest import loan
from v90.core import cohort
from v90.core.graph import ACT
from v90.tests.conftest import flat_gate

SENT = "O_Sent (mail and online)"


def test_a_request_brings_back_only_what_it_names():
    clean = loan()
    damaged = [r for r in clean if r[ACT] not in (SENT, "O_Accepted")]
    back = trial.restored(damaged, clean, [Step(FIND_RECORD, (SENT,))])
    assert {r[ACT] for r in back} == {r[ACT] for r in clean} - {"O_Accepted"}
    assert trial.restored(damaged, clean, []) == damaged


def _setting(world, cut):
    habit = json.loads(trial.HABIT.read_text(encoding="utf-8"))
    return trial.Setting(world, [flat_gate(cut)], questions.load(), habit)


def test_asking_for_everything_settles_every_open_check(world):
    found = trial._shard((_setting(world, 2.0), "edits", 0))
    total = sum(found.values(), Counter())
    assert total["open"] == total["checks"] > 0
    assert total["everything settled"] == total["open"]
    assert all(
        total[f"{w} settled"] <= total["open"] and total[f"{w} merged"] <= total[f"{w} asked"]
        for w in trial.WAYS
    )
    assert found == trial._shard((_setting(world, 2.0), "edits", 0))


def test_a_concluded_check_is_not_asked_about(world):
    total = sum(trial._shard((_setting(world, 0.3), "outage", 0)).values(), Counter())
    assert total["concluded"] and total["concluded"] + total["open"] == total["checks"]


def test_the_habit_names_one_record_each_rule_reads():
    habit = json.loads(trial.HABIT.read_text(encoding="utf-8"))
    assert set(habit) == {f"R{i:02}" for i in range(1, 23) if i != 6}
    assert all(a in trial.activities(k) | {trial.CREATE} for k, a in habit.items())


def _result():
    table = np.zeros((20, len(trial.NAMES), len(trial.COUNTS)))
    row = dict.fromkeys(trial.COUNTS, 1) | {"checks": 21, "open": 10, "confirm": 5, "confirm right": 5}
    row |= {"chosen settled": 9, "fixed settled": 7, "habit settled": 8, "everything settled": 10}
    row |= {"chosen merged": 2, "habit merged": 4}
    table[:] = [row[c] for c in trial.COUNTS]
    return trial.summary(table, Counter({("source_A", "lost", True): 3, ("source_A", "covered", False): 2}))


def test_the_rates_the_checks_and_the_page():
    result = _result()
    rates = result["scopes"]["edits whole"]["rates"]
    assert (rates["chosen settled"], rates["settled more than fixed"]) == (0.9, pytest.approx(0.2))
    assert rates["requests fewer than habit"] == 2
    checks = protocol.judge(result)
    assert [c["key"] for c in checks if c["held"]] == ["N1", "N2", "N3", "N4"]
    page = report.markdown(result | {"checks": checks, "split": "new"})
    assert "90,0%" in page and "Không có người tham gia" in page and "chỉ là mô tả" not in page


def test_an_interval_that_cannot_be_computed_does_not_pass():
    result = _result()
    result["scopes"]["edits whole"]["intervals"]["settled more than fixed"] = None
    assert not protocol.judge(result)[0]["held"]


def test_the_new_cases_need_the_pinned_source(tmp_path):
    other = tmp_path / "other.parquet"
    other.write_bytes(b"not the source")
    with pytest.raises(Exception, match="Unexpected BPIC2017 source"):
        cases.order(other)


@pytest.mark.skipif(not cases.EVENTS.is_file(), reason="the full log is not on this machine")
def test_the_new_cases_are_none_of_the_measured_ones():
    order = cases.order(cases.EVENTS)
    chosen = set(order[cases.POLICY_CASES + cases.CASES :][-cases.NEW :])
    before = cases.POLICY_CASES + cases.CASES + 3000  # external, then the wide run with planted errors
    assert len(chosen) == cases.NEW and not chosen & set(order[:before])
    assert not chosen & set(cohort.dev())
    assert actions.KINDS
