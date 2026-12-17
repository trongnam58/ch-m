from argparse import Namespace
from zipfile import ZipFile

import pytest

from src.loan_v3 import common as c
from v38 import PLAN, benchmark
from v38 import release as r

from .test_experiment import methods
from .test_objects import fixture


def test_verify_recomputes_and_checks_manifest(tmp_path):
    folder = tmp_path / "out"
    args = [
        folder,
        {"c": fixture()},
        "dev",
        "pin",
        {"split": "dev"},
        methods(),
        "smoke",
    ]
    assert r.run(*args) == r.run(*args, verify=True)
    with pytest.raises(FileExistsError):
        r.run(*args)
    with pytest.raises(ValueError):
        r.run(*args[:4], {"split": "other"}, *args[5:], verify=True)
    (folder / "ledger.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError):
        r.run(*args, verify=True)
    with pytest.raises(ValueError):
        r.separate(r.old.BASE / "bad")
    with pytest.raises(ValueError):
        r.separate(r.HOME / "bad")
    with pytest.raises(ValueError):
        r.check("0")
    with pytest.raises(ValueError):
        r.preflight(Namespace(profile="smoke"), "no-pin")


def test_reproduce_zip(tmp_path, monkeypatch):
    # Construct only a disposable candidate if the release has not been pinned yet.
    if not r.LOCK.exists():
        monkeypatch.setattr(r, "LOCK", tmp_path / "lock.json")
        pin = r.freeze()
    else:
        pin = r.old.lf(r.LOCK)
    assert r.check(pin) == pin
    if r.LOCK.parent != r.HOME:
        return
    output = tmp_path / "bundle.zip"
    assert r.package(pin, output) == r.package(pin, output)
    with ZipFile(output) as z:
        assert {
            "v38/__main__.py",
            "v38/lock.json",
            "v37/lock.json",
            "v38/reviewer.html",
        } <= set(z.namelist())
        assert not any(
            name.startswith(("results/", "scratch/")) for name in z.namelist()
        )


def test_reserved_only_synthetic(tmp_path, monkeypatch):
    import pandas as pd

    x = tmp_path / "synthetic.parquet"
    pd.DataFrame({r.d4.CASE: ["dev", "v2", "a", "b", "c"]}).to_parquet(x)
    monkeypatch.setattr(r, "OFFICIAL", x)
    monkeypatch.setitem(c.CONFIG, "official_sha256", c.digest(x))
    monkeypatch.setattr(r.d4, "source_exclusions", lambda packets: {"v2"})
    monkeypatch.setattr(r, "dev", lambda: {"dev": fixture()})
    monkeypatch.setitem(PLAN["reserved"], "size", 3)

    def fake(path, digest, ids):
        assert set(ids) == {"a", "b", "c"}
        return {"a": fixture()[:-1], "b": fixture() * 2, "c": fixture()}

    monkeypatch.setattr(r.m, "load", fake)
    logs, sample = r.reserved([])
    assert (
        set(logs) == {"a"}
        and sample["eligible"] == 1
        and sum(sample["excluded"].values()) == 2
    )


def test_profile_cost():
    values = benchmark.profile_cost(
        {"case": fixture()}, {"fake": lambda rows: rows}, rounds=1
    )
    assert values["fake"]["pairs_per_second"] > 0
