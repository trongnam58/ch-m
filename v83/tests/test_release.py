"""Synthetic checks for the publication boundary. No official input is opened."""

import json

import pytest

from v83 import release as r
from v83.__main__ import main, smoke
from v83.reproduction import inventory


def test_pinned_protocol_and_synthetic_smoke():
    pin = r.PIN.read_text().strip()
    r.verify(pin)
    assert smoke()["R17_missing_terminal_time"] == "UNKNOWN"
    with pytest.raises(ValueError):
        r.verify("0" * 64)


def test_inventory_is_disjoint_and_does_not_include_live_results():
    lists = inventory()
    paths = lists["source.zip"]
    assert {"Run-V83.ps1", "v83/lock.json", "v83/protocol.json"} <= paths
    assert not lists["private-dev.zip"] & paths
    assert not any(path.startswith(("results/", "scratch/")) for path in paths)
    assert not any(
        "/heldout/" in path or "workflow_v83/" in path
        for path in lists["private-dev.zip"]
    )


def test_empty_self_consistent_output_rejected(tmp_path):
    pin = r.PIN.read_text().strip()
    for name in r.FILES:
        (tmp_path / name).write_bytes(b"")
    r.write(
        tmp_path / "manifest.json",
        {
            "version": "8.3",
            "lock": pin,
            "split": "dev",
            "sample": {"evaluated_cases": 125},
            "baseline": "placeholder",
            "runtime": r.runtime(),
            "files": r.frozen.hashes(tmp_path),
        },
    )
    with pytest.raises(ValueError, match="Incomplete output"):
        r.inspect(tmp_path, pin)
    with pytest.raises(ValueError, match="receipt"):
        r.inspect(tmp_path, pin, manifest_pin="changed")


def test_exclusive_attempt_and_failure_receipts(tmp_path):
    with pytest.raises(RuntimeError), r._one_attempt(tmp_path, {"test": True}):
        with pytest.raises(FileExistsError), r._one_attempt(tmp_path, {}):
            pytest.fail("concurrent opening")
        raise RuntimeError("artificial failure")
    assert (tmp_path / "official-failed.json").is_file()
    assert not (tmp_path / "official-completed.json").exists()
    with pytest.raises(FileExistsError), r._one_attempt(tmp_path, {}):
        pytest.fail("retried after failure")


def test_only_one_publication(tmp_path):
    with r._one_attempt(tmp_path, {"test": True}) as result:
        result["manifest"] = "fixture"
    assert (
        json.loads((tmp_path / "official-completed.json").read_bytes())["manifest"]
        == "fixture"
    )
    with pytest.raises(FileExistsError), r._one_attempt(tmp_path, {}):
        pytest.fail("retried after success")


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["heldout", "--confirm-heldout"],
        ["dev", "--confirm-heldout"],
        ["ready"],
    ],
)
def test_cli_never_defaults_to_an_official_run(args):
    with pytest.raises(SystemExit):
        main(args)


def test_owner_gate_in_memory_only(monkeypatch, tmp_path):
    monkeypatch.setattr(r, "OUT", tmp_path)
    calls = []
    monkeypatch.setattr(r, "check", lambda pin: None)

    def reject(*args):
        raise ValueError("bad receipt")

    monkeypatch.setattr(r, "ready", reject)

    def fake(split, pin, workers, confirmed, replay):
        assert (tmp_path / "official-attempt.json").is_file()
        calls.append((split, confirmed, replay))
        return {"manifest": "simulation"}

    monkeypatch.setattr(r, "_run", fake)
    with pytest.raises(ValueError):
        r.experiment("heldout", "pin", confirmed=True, dev_pin="wrong")
    assert not calls and not (tmp_path / "official-attempt.json").exists()
    monkeypatch.setattr(r, "ready", lambda *args: None)
    for options in (
        {},
        {"confirmed": True},
        {"confirmed": True, "dev_pin": "dev", "replay": True},
    ):
        with pytest.raises(ValueError):
            r.experiment("heldout", "pin", **options)
    r.experiment("heldout", "pin", confirmed=True, dev_pin="dev")
    with pytest.raises(FileExistsError):
        r.experiment("heldout", "pin", confirmed=True, dev_pin="dev")
    assert calls == [("heldout", True, False)]
