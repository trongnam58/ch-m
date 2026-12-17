from argparse import Namespace
from zipfile import ZipFile

import pandas as pd
import pytest

from src.loan_v3 import common as c
from v38 import comparators, engine
from v39 import __main__ as cli
from v39 import release as r
from v39 import workflow

from .test_bridge import row
from .test_workflow import linked


def mock_log(tmp_path):
    xs = linked()
    for e in xs[:2]:
        e.update(NumberOfTerms=5, MonthlyCost=10.0)
    xs.extend(
        [
            row(20, "O_Created", "x", 3, "chosen"),
            row(21, "O_Sent (mail and online)", "s", 5, "chosen"),
        ]
    )
    path = tmp_path / "test.parquet"
    pd.DataFrame(xs).drop(columns=["_position"]).to_parquet(path)
    return path


def test_screen_and_verify(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "check", lambda pin: pin)
    data = mock_log(tmp_path)
    dest = tmp_path / "out"

    def go(cmd, digest):
        return cli.execute(
            cli.parser().parse_args(
                [
                    "--lock-sha256",
                    "sha",
                    cmd,
                    "--log",
                    str(data),
                    "--input-sha256",
                    digest,
                    "--output",
                    str(dest),
                ]
            )
        )

    result = go("screen", c.digest(data))
    assert result == go("verify-screen", c.digest(data))
    assert result["cases"] == 1 and result["channels"]["either"]["pairs"] == 22
    assert (dest / "review.html").is_file()
    with pytest.raises(FileExistsError):
        go("screen", c.digest(data))
    with pytest.raises(ValueError):
        go("screen", c.CONFIG["official_sha256"])
    (dest / "review.html").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        go("verify-screen", c.digest(data))


def test_synthetic_reserved_path(tmp_path, monkeypatch):
    data = mock_log(tmp_path)
    monkeypatch.setattr(r.old, "OFFICIAL", data)
    monkeypatch.setattr(
        r.old, "reserved", lambda packets: ({"app": None}, {"sampled": 1})
    )
    monkeypatch.setattr(
        r.old, "dev", lambda: {"synthetic": workflow.observations(linked())}
    )
    monkeypatch.setitem(c.CONFIG, "official_sha256", c.digest(data))
    semantic = {k: dict.fromkeys(comparators.VOCAB, 0.0) for k in comparators.VOCAB}
    monkeypatch.setattr(
        r.old, "controls", lambda args: comparators.methods(engine.flat_panel, semantic)
    )
    args = Namespace(root=tmp_path / "results", review_protocols=[data, data])
    out = r.run(args, "test", True, False)
    assert out["scenarios"] == 301 and out["sample"]["evaluated_cases"] == 1
    assert out == r.run(args, "test", True, True)
    with pytest.raises(ValueError):
        workflow.read(data, c.digest(data), {"missing"})
    with pytest.raises(ValueError):
        r.separate(r.old.BASE)
    with pytest.raises(ValueError):
        r.separate(r.HOME)


def test_phase_gate(monkeypatch, tmp_path):
    def invoke(cmd, *args):
        return cli.execute(
            cli.parser().parse_args(
                ["--root", str(tmp_path), "--lock-sha256", "bad", cmd, *args]
            )
        )

    with pytest.raises(ValueError):
        invoke("check")
    with pytest.raises(SystemExit):
        invoke("heldout-test")
    monkeypatch.setattr(r, "check", lambda pin: pin)
    calls = []

    def fake(args, pin, official, verify):
        calls.append((official, verify))
        return {
            "sample": {"evaluated_cases": 125},
            "scenarios": 301,
            "workflow": {"events": 4800},
            "metrics": "sha",
        }

    monkeypatch.setattr(r, "run", fake)
    monkeypatch.setattr(r.old, "preflight", lambda *a: {"status": "PASS"})
    assert invoke("preflight")["dev_only"]
    assert calls == [(False, True)]
    invoke("heldout-test", "--review-protocols", "fake1", "fake2")
    assert calls[-2:] == [(False, True), (True, False)]
    monkeypatch.setattr(r.old, "preflight", lambda *a: {"status": "FAIL"})
    with pytest.raises(ValueError):
        invoke("heldout-test", "--review-protocols", "fake1", "fake2")


def test_inventory_and_package(monkeypatch, tmp_path):
    if not r.LOCK.exists():
        monkeypatch.setattr(r, "LOCK", tmp_path / "candidate.json")
        pin = r.freeze()
        assert r.check(pin) == pin
        return
    pin = r.lf(r.LOCK)
    out = tmp_path / "release.zip"
    assert r.package(pin, out) == r.package(pin, out)
    with ZipFile(out) as archive:
        assert {
            "v39/review.html",
            "v39/bridge.py",
            "v39/lock.json",
            "v38/lock.json",
        } <= set(archive.namelist())
        assert not any(
            x.startswith(("results/", "scratch/")) for x in archive.namelist()
        )
