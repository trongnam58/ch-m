from dataclasses import replace

import pandas as pd
import pytest

from src.loan_v3 import common as c
from v38 import __main__ as cli
from v38 import comparators, oracle
from v38 import model as m
from v38 import release as r

from .test_objects import fixture


def test_renamed_ids():
    xs = fixture()
    new = [
        replace(e, eid="prefix" + e.eid, offer="prefix" + e.offer if e.offer else None)
        for e in reversed(xs)
    ]
    assert r.masked_id(new) == r.masked_id(xs)
    new[0] = replace(new[0], offer="prefixa")
    assert r.masked_id(new) != r.masked_id(xs)


def test_dirty_log_without_gold(tmp_path, monkeypatch):
    folder = tmp_path / "output"
    log = tmp_path / "dirty.parquet"
    rows = fixture()
    dirty = [replace(e, offer=None) if e.act == m.SENT else e for e in rows]
    pd.DataFrame([e.raw() | {m.wf.CASE: "C"} for e in dirty]).to_parquet(log)
    monkeypatch.setattr(r, "check", lambda pin: pin)

    def blocked(*a):
        raise AssertionError("Oracle must not run on incoming logs")

    monkeypatch.setattr(oracle, "evidence", blocked)

    def go(name, digest):
        return cli.execute(
            cli.parser().parse_args(
                [
                    "--lock-sha256",
                    "pin",
                    name,
                    "--log",
                    str(log),
                    "--input-sha256",
                    digest,
                    "--output",
                    str(folder),
                ]
            )
        )

    first = go("screen", c.digest(log))
    assert first == go("verify-screen", c.digest(log))
    assert first["applications"] == 1
    assert first["states_both_channels"]["UNKNOWN"] >= 2
    row = next(iter(c.lines(folder / "cases.jsonl")))
    assert row["legal_verdict"] is None
    assert row["trace"]["R18"]["status"] == "UNKNOWN"
    assert any(
        req.get("unverified_candidates") == ["b", "a"]
        for req in c.lines(folder / "queue.jsonl")
    )
    with pytest.raises(ValueError):
        go("screen", c.CONFIG["official_sha256"])


def test_dev_gate_only(monkeypatch, tmp_path):
    monkeypatch.setattr(r, "check", lambda pin: pin)

    def invoke(name, profile="dev"):
        return cli.execute(
            cli.parser().parse_args(
                [
                    "--root",
                    str(tmp_path),
                    "--lock-sha256",
                    "pin",
                    "--profile",
                    profile,
                    name,
                ]
            )
        )

    assert invoke("check")["status"] == "PASS"
    with pytest.raises(ValueError):
        invoke("preflight", "smoke")
    monkeypatch.setattr(r.old, "preflight", lambda *a: {"status": "PASS"})
    monkeypatch.setattr(r, "dev", lambda: {"case": fixture()})
    with pytest.raises(ValueError):
        invoke("workflow")
    logs = {i: fixture() for i in range(124)}
    logs[125] = [None] * (4800 - 124 * len(fixture()))
    monkeypatch.setattr(r, "dev", lambda: logs)
    monkeypatch.setattr(r, "controls", lambda a: object())
    calls = []

    def fake(*args):
        calls.append((args[0].name, args[-1]))
        return {"applications": 125}

    monkeypatch.setattr(r, "run", fake)
    assert invoke("preflight")["status"] == "PASS"
    assert calls == [("workflow", True), ("dev", True)]
    invoke("workflow")
    invoke("benchmark")
    assert calls[-2:] == [("workflow", False), ("dev", False)]


def test_encoder_contract(monkeypatch):
    def fake(directory, queries, activities):
        return {
            q: [{"activity": x, "cosine": 0.5} for x in activities] for q in queries
        }

    monkeypatch.setattr(comparators.loan_encoder, "rank", fake)
    assert comparators.similarities("pinned")[m.ACCEPT][m.CREATED] == 0.5
