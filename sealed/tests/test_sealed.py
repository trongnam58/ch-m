"""The sealed run opens D4 once, keeps v9.0 first and never retries the older chain. D4 is not read here."""

import json
import shutil

import pytest

from sealed import cohort, run
from v90.base.tests.conftest import loan, raw, rows, small  # noqa: F401 - shared fixtures

SAMPLE = {"sampled": 512, "eligible": 510, "shifted_aliases_removed": 12}
PINS = {"v90": "a", "openlaw": "b"}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """The run with every reader and every heavy step replaced; `calls` keeps the order."""
    calls = []
    monkeypatch.setattr(run, "OUT", tmp_path)
    monkeypatch.setattr(run, "pins", lambda: PINS)
    monkeypatch.setattr(run, "old_gates", lambda: calls.append("gates"))
    monkeypatch.setattr(run, "old_started", lambda: "older" in calls)
    monkeypatch.setattr(run, "free_gb", lambda: 99.0)
    monkeypatch.setattr(run, "rehearsed", lambda now: [])
    monkeypatch.setattr(cohort, "sealed", lambda: calls.append("load") or ({}, {"evaluated_cases": 0}))

    def measure(logs, sample, folder, workers):
        calls.append("measure")
        folder.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(run, "measure", measure)
    monkeypatch.setattr(run, "measured", lambda folder: "measure" in calls)
    monkeypatch.setattr(run, "older", lambda workers: calls.append("older"))
    return calls


def test_v90_is_scored_before_the_older_chain_and_after_the_receipt(desk, tmp_path):
    run.owner(run.seal(PINS), 1)
    assert desk == ["gates", "load", "measure", "older"]
    kept = json.loads((tmp_path / "attempt.json").read_text(encoding="utf-8"))
    assert kept["pins"] == PINS


def test_a_wrong_pin_or_a_missing_rehearsal_stops_before_d4(desk, tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        run.owner("0" * 64, 1)
    monkeypatch.setattr(run, "rehearsed", lambda now: ["chưa diễn tập"])
    with pytest.raises(SystemExit):
        run.owner(run.seal(PINS), 1)
    assert "load" not in desk and not (tmp_path / "attempt.json").exists()


def test_a_failed_gate_leaves_d4_unopened(desk, tmp_path, monkeypatch):
    def fail():
        raise ValueError("gate")

    monkeypatch.setattr(run, "old_gates", fail)
    with pytest.raises(ValueError):
        run.owner(run.seal(PINS), 1)
    assert "load" not in desk and not (tmp_path / "attempt.json").exists()


def test_an_interrupted_score_continues_with_the_same_code_only(desk, monkeypatch):
    good = run.measure

    def crash(*args):
        raise MemoryError

    monkeypatch.setattr(run, "measure", crash)
    with pytest.raises(MemoryError):
        run.owner(run.seal(PINS), 1)
    assert "older" not in desk
    other = {**PINS, "v90": "changed"}
    monkeypatch.setattr(run, "pins", lambda: other)
    with pytest.raises(SystemExit):
        run.owner(run.seal(other), 1)
    monkeypatch.setattr(run, "pins", lambda: PINS)
    monkeypatch.setattr(run, "measure", good)
    run.owner(run.seal(PINS), 1)
    assert desk.count("gates") == 2 and desk[-2:] == ["measure", "older"]


def test_check_says_so_when_d4_was_opened(tmp_path, monkeypatch, capsys):
    from sealed.__main__ import main

    monkeypatch.setattr(run, "OUT", tmp_path)
    (tmp_path / "attempt.json").write_text("{}", encoding="utf-8")
    assert main(["check"]) == 1
    assert "D4 đã mở" in capsys.readouterr().out


def test_a_saved_v90_score_is_kept_and_only_the_readings_layer_runs(tmp_path, monkeypatch):
    from openlaw import measure as notes
    from v90 import evaluate, output

    shutil.copytree(output.RESULTS / "dev", tmp_path / "v90")
    monkeypatch.setattr(cohort, "world", lambda logs: None)
    monkeypatch.setattr(evaluate, "run", lambda *a: pytest.fail("v9.0 was scored again"))
    monkeypatch.setattr(notes, "run", lambda *a: {"scopes": {}})
    monkeypatch.setattr(notes, "unchanged", lambda *a: ["clean pairs"])
    with pytest.raises(ValueError, match="clean pairs"):
        run.measure({}, SAMPLE, tmp_path, 1)
    assert not run.measured(tmp_path)


def test_finished_parts_are_never_run_again(desk):
    run.owner(run.seal(PINS), 1)
    run.owner(run.seal(PINS), 1)
    assert desk == ["gates", "load", "measure", "older"]


def test_the_older_chain_waits_for_memory(desk, monkeypatch):
    monkeypatch.setattr(run, "free_gb", lambda: run.OLD_GB - 1)
    run.owner(run.seal(PINS), 1)
    assert desk[-1] == "measure"


def test_roles_come_from_dev_and_errors_from_a_fixed_part(small, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cohort.facts89, "dev", lambda: small)
    logs = {f"new-{i}": v for i, v in enumerate(small.logs.values())}
    world = cohort.world(logs, 2)
    assert world.base.policy == small.policy and world.base.split == cohort.SPLIT
    assert len(world.base.logs) == 2 and len(world.base.clean) == len(logs)
    assert world.base.logs.keys() == cohort.world(dict(reversed(logs.items())), 2).base.logs.keys()
    with pytest.raises(ValueError):
        cohort.world(dict(small.logs), 2)


def test_the_loader_gives_dev_rows_as_v90_reads_them():
    from v52 import release as provider
    from v90.core import cohort as reader

    logs, _ = provider.load("dev", False)
    assert repr(logs) == repr(reader.dev())


def test_the_reports_name_this_cohort():
    from openlaw import report as notes
    from v90 import report

    audit = {
        "split": cohort.SPLIT,
        "cases": 500,
        "studied_cases": 300,
        "cohort": SAMPLE,
    }
    with run.wording(audit):
        assert "500" in report._origin(audit) and "D4" in report._origin(audit)
        assert cohort.SPLIT in notes.WHERE
    assert cohort.SPLIT not in notes.WHERE


def test_the_rehearsal_asks_the_reader_for_external_cases_only(monkeypatch):
    from v38 import release as v38
    from v90.base.external import PUBLIC
    from v90.core import cohort as reader

    class Asked(Exception):
        pass

    load = v38.m.load

    def stop(path, sha, ids=None):
        if ids is None:  # the dev log
            return load(path, sha)
        raise Asked(ids)

    monkeypatch.setattr(v38.m, "load", stop)
    with pytest.raises(Asked) as seen:
        cohort.stand_in()
    frame, audit = reader.select(v38.OFFICIAL, PUBLIC, "external", cohort.STAND_IN)
    assert set(seen.value.args[0]) == set(frame[reader.CASE].astype(str)) and audit["reserved_verified"]
