"""Exercise the CLI contract and publication without touching reserved records."""

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from v5.graph import CASE
from v55.controls import cases

from . import baseline, release
from .__main__ import ask, main


def test_real_smoke_replay(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "BASE", tmp_path / "experiment")
    monkeypatch.setattr(release, "check", lambda pin: {"official_output_exists": False})
    monkeypatch.setattr(release, "verify_lock", lambda pin: None)
    r = release.run("smoke", "pin", 1)
    assert r["summary"]["views"] == 46
    folder = Path(r["output"])
    with pytest.raises(FileExistsError):
        release.run("smoke", "pin", 1)
    repeat = release.run("verify-smoke", "pin", 1)
    assert repeat["digest"] == r["digest"]
    if shutil.which("node"):
        code = (
            (folder / "dashboard.html")
            .read_text(encoding="utf-8")
            .split("<script>")[1]
            .split("</script>")[0]
        )
        subprocess.run(["node", "--check"], input=code.encode(), check=True)
    (folder / "methods.csv").write_bytes(b"changed")
    with pytest.raises(ValueError):
        release.run("verify-smoke", "pin", 1)


def test_isolated_preflight():
    assert baseline.isolated()["heldout_read"] is False


def test_no_second_holdout(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "BASE", tmp_path)
    monkeypatch.setattr(release, "check", lambda pin: {"official_output_exists": True})
    with pytest.raises(ValueError, match="already used"):
        release.run("heldout", "pin", 1, confirmed=True)
    with pytest.raises(ValueError):
        release.external_report(tmp_path, 1, False)
    with pytest.raises(ValueError):
        release.run("dev", "pin", 0)


def test_nested_progress_and_staging(tmp_path, monkeypatch):
    # Fake isolated child returns progress lines. It never reads a real record.
    monkeypatch.setattr(baseline, "snapshot", lambda sandbox: None)

    def stub(cmd, cwd, **kwargs):
        assert "--confirm-heldout" in cmd
        path = cwd / "results/loan/workflow_v55/heldout"
        path.mkdir(parents=True)
        (path / "manifest.json").write_bytes(b"{}")
        log = "progress\n" + json.dumps(
            {"manifest_sha256": baseline.sha(b"{}")}, indent=2
        )
        return SimpleNamespace(stdout=log.encode())

    monkeypatch.setattr(baseline.subprocess, "run", stub)
    monkeypatch.setattr(baseline.v55, "inspect", lambda *args: None)
    baseline.isolated("heldout", confirmed=True, output=tmp_path / "stub")
    assert (tmp_path / "stub/manifest.json").exists()


def test_external_guard(tmp_path, monkeypatch):
    from v60 import data

    monkeypatch.setattr(data, "select", lambda *args: (None, {"cases": 0}))
    with pytest.raises(ValueError, match="population"):
        release.external_report(tmp_path, 1, True)
    assert sum(release._count(next(iter(cases()))[2]).values()) == 22


def test_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "check", lambda pin: {"status": "PASS"})

    def cli(mode, *args):
        return main([mode, "--lock-sha256", "pin", *args])

    assert cli("check")["status"] == "PASS"
    with pytest.raises(SystemExit):
        cli("dev", "--register", "ignored")
    with pytest.raises(SystemExit):
        cli("ask", "--question", "R12")
    with pytest.raises(SystemExit):
        cli("check", "--proposal", "ignored")
    with pytest.raises(ValueError):
        cli(
            "feedback",
            "--register",
            "a",
            "--register-sha256",
            "b",
            "--reply",
            "file",
            "--output",
            "../x",
        )
    with pytest.raises(ValueError):
        cli("heldout")
    with pytest.raises(ValueError):
        cli("verify-heldout")
    with pytest.raises(ValueError):
        cli("external")
    rows = next(rows for _, name, rows, _ in cases() if name == "bounded_contact")
    monkeypatch.setattr(release, "load", lambda *args: ({"fixture": rows}, {}))
    path = tmp_path / "grant.json"
    grant = {
        "case": rows[0][CASE],
        "role": "operator",
        "purpose": "status",
        "assigned": True,
        "acted": False,
        "revoked": False,
        "events": [],
    }
    path.write_text(json.dumps(grant))
    assert (
        cli("ask", "--question", "Trạng thái R12", "--grant", str(path))["result"][
            "kind"
        ]
        == "status"
    )
    assert ask("R12 và R20", path, None) == {"kind": "withheld"}
    path.write_text(json.dumps(grant | {"revoked": True}))
    assert ask("Trạng thái R12", path, None) == {"kind": "withheld"}
    path.write_text(json.dumps(grant | {"events": "*"}))
    with pytest.raises(ValueError):
        ask("Trạng thái R12", path, None)


def test_governed_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "LOCK", tmp_path / "lock.json")
    files = release.sources()
    release.LOCK.write_bytes(json.dumps(files).encode())
    pin = baseline.sha(release.LOCK.read_bytes())
    monkeypatch.setattr(
        baseline, "isolated", lambda: {"status": "PASS", "heldout_read": False}
    )
    assert release.check(pin)["status"] == "PASS"
    monkeypatch.setattr(release, "sources", dict)
    with pytest.raises(ValueError):
        release.verify_lock(pin)
