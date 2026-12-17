import runpy
from argparse import Namespace
from unittest.mock import Mock
from zipfile import ZipFile

import pandas as pd
import pytest

from src.loan_v3 import common, d4
from v37 import cache, cli, controls, release, study, workflow


@pytest.fixture
def authorized(monkeypatch):
    monkeypatch.setattr(release, "check", lambda p: p)
    return "f" * 64


def test_review_receipt_replay_and_resealed_tamper(tmp_path, authorized):
    h = runpy.run_path(str(common.ROOT / "tests/test_v35_regression.py"))
    events = tmp_path / "cases.parquet"
    pd.concat([h["frame"](str(i), [h["X"], h["A"]]) for i in range(4)]).to_parquet(
        events, index=False
    )
    root = tmp_path / "run"
    args = Namespace(
        command="workflow",
        out=root,
        events=events,
        batch="study-a",
        cohort="natural",
        encoder=None,
        lock_sha256=authorized,
    )
    info = workflow.report(args)
    args.receipt_sha256 = info["receipt_sha256"]
    args.command = "verify-workflow"
    assert workflow.report(args)["events"] == 8
    args.queue = root / workflow.QUEUE
    args.out = args.study = tmp_path / "study"
    args.reviewers = ["r1", "r2"]
    args.references = ["ref1", "ref2"]
    args.adjudicator = "judge"
    args.budget_seconds = 30
    args.baseline = "raw"
    args.seed = "qa"
    for k, bad in [
        ("batch", "wrong"),
        ("receipt_sha256", "0" * 64),
        ("cohort", "challenge"),
    ]:
        with pytest.raises(ValueError):
            study.prepare(Namespace(**(vars(args) | {k: bad})))
    result = study.prepare(args)
    args.design_sha256 = result["design_sha256"]
    assert common.read(args.study / "design.sha256") == args.design_sha256
    design = common.read(args.study / "design.json")
    assert design["lineage"]["receipt_sha256"] == info["receipt_sha256"]
    gold = ("positive", "verified_creation", "0 1")
    h["reveal"](args, design, gold, gold)
    for key in design["packets"]:
        h["fill"](args.study / "second" / key, gold, "2")
    args.command = "human-score"
    args.out = tmp_path / "score.json"
    report = study.continuation(args)
    proof = common.read(
        common.check_sha(tmp_path / "score.json.lineage.json", report["lineage_sha256"])
    )
    assert proof["lineage"] == design["lineage"] and proof[
        "report_sha256"
    ] == common.digest(args.out)
    meta = args.queue.parent / "manifest.json"
    args.out = tmp_path / "another"
    rows = common.lines(args.queue)
    rows[0]["events"][0]["score"] = "0"
    args.queue.write_text(
        "".join(common.encode(r) + "\n" for r in rows), encoding="utf8"
    )
    changed = common.read(meta)
    changed["files"]["queue.jsonl"] = common.digest(args.queue)
    for empty in (False, True):
        if empty:
            changed["inputs"] = {}
        meta.write_text(common.encode(changed), encoding="utf8")
        with pytest.raises(ValueError):
            study.prepare(args)
    assert not args.out.exists()


def reserved(tmp_path, authorized):
    return Namespace(
        command="prepare",
        root=tmp_path,
        lock_sha256=authorized,
        encoder=None,
        events=None,
        split="heldout_test",
        exclude_protocol=[tmp_path / "a", tmp_path / "b"],
    )


def test_validate_exclusions_before_open(tmp_path, authorized, monkeypatch):
    args = reserved(tmp_path, authorized)
    for p in args.exclude_protocol:
        p.write_text("{}")
    reader = Mock(side_effect=AssertionError("Unexpected log access"))
    monkeypatch.setattr(release.dataset, "cohort", reader)
    with pytest.raises(ValueError, match="pinned"):
        release.execute(args)
    monkeypatch.setattr(d4, "review_exclusions", lambda *_: set())
    monkeypatch.setattr(
        release, "preflight", lambda *_: {"saved_results_verified": False}
    )
    with pytest.raises(ValueError, match="saved dev"):
        release.execute(args)
    reader.assert_not_called()


def test_reserved_synthetic_replay(tmp_path, authorized, monkeypatch):
    builder = runpy.run_path(str(common.ROOT / "tests/test_release_v35_heldout.py"))
    items, design = builder["heldout_items"]()
    args = reserved(tmp_path, authorized)
    monkeypatch.setattr(d4, "review_exclusions", lambda *_: set())
    monkeypatch.setattr(
        release, "preflight", lambda *_: {"saved_results_verified": True}
    )
    monkeypatch.setattr(release.dataset, "cohort", lambda *_: (items, design))
    monkeypatch.setattr(release.experiment, "rankings", lambda *_: builder["ranks"])
    for cmd in ("prepare", "run", "verify"):
        args.command = cmd
        assert release.execute(args)["status"] == "PASS"
    root = tmp_path / args.split / "results"
    metrics = common.read(root / "metrics.json")
    assert "dev_only" not in metrics
    path = root / "return_controls.jsonl"
    rows = common.lines(path)
    rows[0]["candidate"] = "wrong"
    path.write_text("".join(common.encode(r) + "\n" for r in rows), encoding="utf8")
    m = common.read(root / "manifest.json")
    m["files"][path.name] = common.digest(path)
    (root / "manifest.json").write_text(common.encode(m))
    with pytest.raises(ValueError, match="Replay"):
        release.execute(args)


def test_unidentified_return_never_counts():
    rows = [
        d4.record(d4.CREATE, "2025-01-01T01:00+00:00", "x"),
        d4.record(d4.RETURN, "2025-01-01T02:00+00:00", "r", "x"),
        d4.record(d4.ACCEPT, "2025-01-01T03:00+00:00", "a"),
    ]
    assert controls.candidate(rows) == "x"
    for eid in ("x", "a", None, " "):
        assert (
            controls.candidate([rows[0], dict(rows[1], event_id=eid), rows[2]]) is None
        )


def test_cache_settings_and_response_contract(tmp_path, monkeypatch):
    monkeypatch.setattr("openai.OpenAI", Mock())

    def client(**kw):
        return cache.RealLLMClient(
            api_key="secret-test", cache_file=tmp_path / "responses", **kw
        )

    keys = {
        client(**kw)._make_key([], 0)
        for kw in [
            {},
            {"max_completion_tokens": 5},
            {"prompt_version": "new"},
            {"model_name": "new"},
        ]
    }
    assert len(keys) == 4
    c = client(required_fields=["rules"])
    for value in ["{}", "[]", "bad", '{"bad":1}', '{"rules":NaN}']:
        assert not c._valid(value)
    assert c._valid('{"rules":[]}')
    assert b"secret-test" not in c.cache_path.read_bytes()


def test_wrong_pin_and_baseline_paths():
    with pytest.raises(ValueError, match="trusted"):
        release.check("0" * 64)
    with pytest.raises(ValueError):
        release.separate(release.baseline.BASE / "tmp")
    with pytest.raises(SystemExit):
        cli.main(["preflight"])


def test_release_and_packaging(tmp_path, monkeypatch):
    if not release.LOCK.exists():
        monkeypatch.setattr(release, "LOCK", tmp_path / "draft.json")
        pin = release.freeze()
        assert release.check(pin) == pin
        return
    pin = release.lf(release.LOCK)
    release.check(pin)
    out = tmp_path / "copy.zip"
    fingerprint = release.archive(pin, out)
    assert fingerprint["sha256"] == common.digest(out)
    with ZipFile(out) as f:
        assert {
            "v37/README.md",
            "v37/documents.json",
            "v37/lock.json",
            "v37/tests/test_symbolic.py",
        } <= set(f.namelist())
        assert all(
            not n.startswith(("results/", "archive/", ".env")) for n in f.namelist()
        )
