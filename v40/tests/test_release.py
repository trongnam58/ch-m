"""Release gates, archival integrity and CLI isolation. No real reserved input."""

from argparse import Namespace
from zipfile import ZipFile

import pandas as pd
import pytest

from src.loan_v3 import common as c
from v38 import model as m
from v40 import PLAN
from v40 import __main__ as cli
from v40 import release as r
from v40 import study as s

from .test_rules import sample
from .test_study import logs as fake_logs
from .test_study import synthetic


def parse(*args):
    return cli.parser().parse_args(["--lock-sha256", "test", *map(str, args)])


def test_release_chain(tmp_path, monkeypatch):
    source = r.inputs()
    assert source["baseline"] == PLAN["baseline"]
    assert "v39/lock.json" in source["sources_lf"]
    assert "v40/lock.json" not in source["sources_lf"]
    assert "v40/reviewer.html" in source["sources_lf"]
    monkeypatch.setattr(r, "inputs", lambda: source)
    monkeypatch.setattr(r, "LOCK", tmp_path / "lock.json")
    pin = r.freeze()
    with pytest.raises(FileExistsError):
        r.freeze()
    with pytest.raises(ValueError):
        r.check(None)
    with pytest.raises(ValueError):
        r.check("0" * 64)
    assert cli.execute(Namespace(cmd="check", lock_sha256=pin))["status"] == "PASS"
    source["baseline"] = "changed"
    with pytest.raises(ValueError):
        r.check(pin)


def test_archive_is_independent_of_working_data(tmp_path, monkeypatch):
    data = r.inputs()
    lock = tmp_path / "lock.json"
    c.dump(lock, data)
    pin = r.lf(lock)
    monkeypatch.setattr(r, "LOCK", lock)
    monkeypatch.setattr(r, "inputs", lambda: data)
    # Simulate a staged lock during tests before official freeze.
    actual = r.c.ROOT / "v40/lock.json"
    original = type(actual).read_bytes
    monkeypatch.setattr(
        type(actual), "read_bytes", lambda p: original(lock if p == actual else p)
    )
    out = tmp_path / "test.zip"
    assert r.package(pin, out) == r.package(pin, out)
    with ZipFile(out) as z:
        assert z.testzip() is None and "v40/reviewer.html" in z.namelist()
        assert not any(p.startswith("results/") for p in z.namelist())
    out.write_bytes(b"changed")
    with pytest.raises(ValueError):
        r.package(pin, out)


def test_separate_and_explicit_holdout(monkeypatch, tmp_path):
    for path in (r.old.BASE / "dev", r.HOME, r.old.old.BASE):
        with pytest.raises(ValueError):
            r.separate(path)
    with pytest.raises(SystemExit):
        parse("heldout-test")
    calls = []
    monkeypatch.setattr(r, "check", lambda pin: pin)
    monkeypatch.setattr(r.old, "preflight", lambda args, pin: {"status": "PASS"})

    def stub(args, pin, official, verify):
        calls.append((official, verify))
        return {
            "sample": {"evaluated_cases": 125},
            "workflow": {"events": 4800, "rules": 25},
            "scenarios": 136,
            "metrics": "stub",
        }

    monkeypatch.setattr(r, "run", stub)
    for cmd in ("dev", "verify-dev", "preflight"):
        cli.execute(parse("--root", tmp_path, cmd))
    assert calls == [(False, False), (False, True), (False, True)]
    for name in ("heldout-test", "verify-heldout"):
        cli.execute(parse("--root", tmp_path, name, "--review-protocols", "a", "b"))
    assert calls[3:] == [(False, True), (True, False), (False, True), (True, True)]
    monkeypatch.setattr(r.old, "preflight", lambda *a: {"status": "FAIL"})
    with pytest.raises(ValueError):
        cli.execute(parse("heldout-test", "--review-protocols", "a", "b"))
    assert len(calls) == 7


def test_cli_screen_and_receipt_replay(tmp_path, monkeypatch):
    source = tmp_path / "log.parquet"
    pd.DataFrame(sample()).drop(columns="_position").to_parquet(source)
    monkeypatch.setattr(r, "check", lambda pin: pin)
    digest = c.digest(source)
    flags = ["--log", source, "--input-sha256", digest]
    with pytest.raises(ValueError):
        cli.execute(
            parse(
                "screen",
                "--output",
                tmp_path / "screen",
                "--log",
                source,
                "--input-sha256",
                c.CONFIG["official_sha256"],
            )
        )
    out = tmp_path / "receipt"
    receipt = cli.execute(
        parse("receipt", *flags, "--output", out, "--export-id", "test")
    )
    dest = tmp_path / "screen"
    opts = [
        *flags,
        "--output",
        dest,
        "--receipt",
        out / "receipt.json",
        "--receipt-sha256",
        receipt["receipt"],
    ]
    s1 = cli.execute(parse("screen", *opts))
    assert s1["integrity"] == {"matched": 1} and s1["rules"] == 25
    assert s1 == cli.execute(parse("verify-screen", *opts))
    with pytest.raises(FileExistsError):
        cli.execute(parse("screen", *opts))
    (dest / "review.html").write_text("tampered")
    with pytest.raises(ValueError):
        cli.execute(parse("verify-screen", *opts))


def test_mocked_evaluation_and_matched_baseline(monkeypatch, tmp_path):
    args = parse("--root", tmp_path / "new", "dev")
    logs = {"app": sample()}
    sample_info = {"split": "dev", "evaluated_cases": 1, "shifted_aliases_removed": 0}
    events = {"app": r.old.workflow.observations(sample())}
    folder = tmp_path / "previous"
    folder.mkdir()
    r.save_workflow(folder, logs, "test")
    c.seal(
        folder,
        "experiment-v39",
        source=PLAN["baseline"],
        input_hash="test",
        sample=sample_info,
    )
    monkeypatch.setattr(r.old, "dataset", lambda *a: (logs, {"split": "dev"}, "test"))
    monkeypatch.setattr(r.old.old, "dev", lambda: events)
    monkeypatch.setattr(
        r, "baseline", lambda *a: (folder, c.read(folder / "manifest.json"))
    )
    monkeypatch.setattr(r.learning, "models_for", lambda *a: None)
    monkeypatch.setattr(r.learning, "evaluate", lambda *a: {"all": {}})
    monkeypatch.setattr(r.workflow, "check_catalog", lambda *_: True)
    out = r.run(args, "test", False, False)
    assert out == r.run(args, "test", False, True)
    assert out["scenarios"] == 136
    assert c.read(args.root / "dev/comparison.json")["channels"][m.MAIN]["pairs"] == 16
    with pytest.raises(ValueError):
        r.paired(folder, [])


def test_mock_reserved_baseline_replays_existing(monkeypatch, tmp_path):
    seen = []

    def replay(args, pin, official, verify):
        assert official and pin == PLAN["baseline"]
        seen.append(verify)
        base = args.root / "heldout_test"
        if not verify:
            base.mkdir(parents=True)
            c.seal(base, "experiment-v39", source=pin)

    monkeypatch.setattr(r.old, "run", replay)
    args = Namespace(root=tmp_path)
    for verify in (False, False, True):
        r.baseline(args, True, verify)
    assert seen == [False, True, True]


def test_cli_pilot(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "check", lambda pin: pin)
    monkeypatch.setattr(
        r.old, "dataset", lambda args, official: (fake_logs(), None, None)
    )
    folder = tmp_path / "forms"
    prepared = cli.execute(parse("human-prepare", "--folder", folder))
    opts = ["--folder", folder, "--design-sha256", prepared["design"]]
    assert cli.execute(parse("verify-study", *opts))["status"] == "PASS"
    packs = c.read(folder / "design.json")["packets"]
    for p in s.READERS:
        synthetic(folder / "references", packs[p])
    assert cli.execute(parse("human-adjudicate", *opts))["disputes"] == 0
    gold = cli.execute(parse("human-seal", *opts))["gold"]
    for p in s.PEOPLE:
        synthetic(folder / "participants", packs[p])
    result = cli.execute(parse("human-score", *opts, "--gold-sha256", gold))
    assert result["C"]["correct"] == 25
