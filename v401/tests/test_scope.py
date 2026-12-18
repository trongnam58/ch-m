"""No participant or official data. Simulate only the orchestration boundary."""

from argparse import Namespace

import pytest

from src.loan_v3 import common as c
from v40.tests.test_rules import sample
from v401 import release as r


def test_column_scope_and_labels(tmp_path):
    body = r.save_workflow(tmp_path, {"app": sample()}, "synthetic")
    comparison = r.paired(tmp_path, body["records.jsonl"])
    assert len(comparison["codes"]) == 16
    for group in comparison["channels"].values():
        assert "supported_v40" not in group
        assert group["supported_v401_observed"] > group["supported_v401_strict"]


def test_sampling_mismatch_blocks_reader(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "check", lambda pin: pin)
    monkeypatch.setattr(r.workflow, "catalog", lambda *args: True)
    monkeypatch.setattr(
        r.old.old, "dataset", lambda *args: pytest.fail("reader called")
    )
    monkeypatch.setattr(r.cohort, "FILE", tmp_path / "missing")
    args = Namespace(
        cmd="heldout-test",
        root=tmp_path,
        upstream=None,
        review_protocols=[],
        commitment_sha256="broken",
    )
    with pytest.raises(ValueError):
        r.run(args, "test", True, False)


def test_synthetic_replay_after_sampling(tmp_path, monkeypatch):
    args = Namespace(
        cmd="heldout-test",
        root=tmp_path,
        upstream=None,
        review_protocols=[],
        commitment_sha256="dummy",
    )
    monkeypatch.setattr(r, "check", lambda pin: pin)
    monkeypatch.setattr(r.workflow, "catalog", lambda *args: True)
    monkeypatch.setattr(r.cohort, "verify", lambda *args: {"ids_digest": "synthetic"})
    logs = {"app": sample()}
    sample_design = {"split": "heldout_test", "ids_digest": "synthetic"}
    monkeypatch.setattr(
        r.old.old, "dataset", lambda *args: (logs, sample_design, "dummy")
    )
    monkeypatch.setattr(r.old.old.old, "dev", dict)
    monkeypatch.setattr(r.learning, "models_for", lambda *args: None)
    monkeypatch.setattr(r.learning, "evaluate", lambda *args: {})
    folder = tmp_path / "fixture"
    folder.mkdir()
    r.save_workflow(folder, logs, "dummy")
    mock = {
        "sample": sample_design | {"evaluated_cases": 1, "shifted_aliases_removed": 0},
        "input_hash": "dummy",
    }
    monkeypatch.setattr(r.old, "baseline", lambda *args: (folder, mock))
    assert r.run(args, "test", True, False)["status"] == "WRITTEN_PENDING_REPLAY"
    args.cmd = "verify-heldout"
    assert r.run(args, "test", True, True)["scenarios"] == 136
    assert (
        c.read(tmp_path / "heldout_test/manifest.json")["sample"]["commitment_sha256"]
        == "dummy"
    )
