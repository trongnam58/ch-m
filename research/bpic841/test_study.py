"""No production heldout loader or result directories are used in these tests."""

from collections import Counter
from types import SimpleNamespace

import pytest

from v5.graph import key
from v82.samples import fixture
from v83 import integration
from v84.cqe import choose
from v84.service import Scenario, Snapshot, menu

from . import bridge, study
from . import utility as u
from .__main__ import run


@pytest.fixture(autouse=True)
def no_log(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("No real cohort permitted in tests")

    monkeypatch.setattr(bridge.provider, "load", blocked)
    monkeypatch.setattr(bridge.release, "experiment", blocked)


def test_default_only_checks(monkeypatch):
    monkeypatch.setattr(study, "ready", lambda p: "safe")
    assert run([]) == "safe"


@pytest.mark.parametrize(
    "args",
    [
        ["heldout"],
        ["heldout", "--lock-sha256", "x"],
        ["heldout", "--confirm-heldout"],
        ["ready", "--confirm-heldout"],
        ["dev", "--confirm-heldout"],
        ["report", "--confirm-heldout"],
        ["heldout", "--confirm", "--lock-sha256", "x"],
    ],
)
def test_reject_ambiguous_commands(args):
    with pytest.raises(SystemExit):
        run(args)


def test_handoff_preserves_caller_and_restores_provider(monkeypatch):
    rows = {"dev": [{"x": 1}]}
    payload = (rows, {"evaluated_cases": 1})
    calls = []

    def original(split, confirmed):
        calls.append((split, confirmed))
        return payload

    monkeypatch.setattr(bridge.provider, "load", original)
    with pytest.raises(RuntimeError), bridge.observe("dev") as captured:
        with pytest.raises(ValueError):
            bridge.provider.load("dev", True)
        assert bridge.provider.load("dev", False) is payload
        rows["dev"][0]["x"] = 2
        assert captured[0][0]["dev"][0]["x"] == 1
        with pytest.raises(ValueError):
            bridge.provider.load("dev", False)
        raise RuntimeError()
    assert bridge.provider.load is original
    assert calls == [("dev", False)]


def test_missing_handoff(monkeypatch):
    monkeypatch.setattr(bridge.release, "experiment", lambda *a, **kw: {})
    with pytest.raises(ValueError, match="handoff"):
        bridge.technical("dev")


def test_synthetic_roles_and_denominators():
    rows = fixture()
    cid = Snapshot(Scenario(rows)).case.graph.case
    row = {"case_key": key(cid), **integration.evaluate_case(rows)}
    data = u.evaluate({cid: rows}, [row])
    n = data["stable"]
    assert n > 0
    for grid in data["rates"].values():
        t = grid["totals"]
        assert t["attempts"] == n * 10
        assert t["filter_compared"] + t["filter_unavailable"] == 220
        assert sum(c["compared"] for c in grid["by_rule"].values()) == t["compared"]
    assert data["roles"]["prior_actor"] == {"withheld": n}
    assert data["roles"]["reviewer"] == {"status": n}
    for invalid in (
        [],
        [row, row],
        [dict(row, revision="other")],
        [dict(row, decisions={})],
    ):
        with pytest.raises(ValueError):
            u.evaluate({cid: rows}, invalid)


def test_corrupted_proof_is_rejected():
    import json

    snap = Snapshot(Scenario(fixture()))
    g = snap.case.graph
    a = u.audience(g.case, frozenset(g.rules), frozenset(g.ids))
    packet = json.loads(choose([menu(snap, a, "R21")], [None], "permitted")[0])
    groups = u.paths(snap.case, "R21")
    assert u.check_reply(snap, a, "R21", packet, groups) > 0
    with pytest.raises(ValueError):
        u.check_reply(snap, a, "R21", packet, ((),))
    packet["evidence"][0]["ref"] = "E999"
    with pytest.raises(ValueError):
        u.check_reply(snap, a, "R21", packet, groups)


def test_common_limit_and_no_estimable_denominator():
    t = Counter()
    u.record(t, {"fixed": (None, {}), "legacy": (0, {}), "alternative": (3, {})})
    assert t["attempts"] == t["limits"] == t["fixed_limits"] == 1
    assert t["compared"] == t["alternative"] == 0
    assert u.paired([(0, 0)])["delta"] is None


def test_missing_confirmation_and_bad_pin_stop_before_reservation(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(study, "OUT", tmp_path)
    monkeypatch.setattr(study, "base", lambda: "x")
    monkeypatch.setattr(study, "LOCK", tmp_path / "lock")
    study.LOCK.write_bytes(b"{}")
    with pytest.raises(ValueError, match="confirmation"):
        study.owner("x")
    with pytest.raises(ValueError, match="Wrong study"):
        study.owner("x", confirmed=True)
    assert not (tmp_path / "official-attempt.json").exists()


@pytest.mark.parametrize("fail", [True, False])
def test_exclusive_owner_path_uses_temporary_synthetic_outputs(
    tmp_path, monkeypatch, fail
):
    root = tmp_path / "synthetic"
    pin = "a" * 64
    monkeypatch.setattr(study, "OUT", root)
    monkeypatch.setattr(study, "base", lambda: "source")
    monkeypatch.setattr(study, "lock", lambda p: pin)
    monkeypatch.setattr(study, "identity", lambda p: {"study_sha256": p})
    monkeypatch.setattr(study, "ready", lambda p: {"source": "source"})
    monkeypatch.setattr(study, "verified", lambda split: {"split": split})
    monkeypatch.setattr(study, "inspect", lambda *args: "test-digest")
    calls = []

    def fake(folder, split, source, study_pin, *, confirmed):
        assert split == "heldout" and confirmed is True and study_pin == pin
        assert study.read(root / "official-attempt.json")["state"] == "started"
        calls.append(split)
        if fail:
            raise RuntimeError("simulated interrupted process")
        return "test-digest"

    monkeypatch.setattr(study, "build", fake)
    if fail:
        with pytest.raises(RuntimeError):
            study.owner(pin, confirmed=True)
        assert (root / "official-failed.json").is_file()
        assert not (root / "heldout").exists()
        with pytest.raises(FileExistsError):
            study.report(pin)
    else:
        assert study.owner(pin, confirmed=True)["manifest"] == "test-digest"
        assert study.report(pin)["raw_log_read"] is False
        (root / "official-completed.json").write_bytes(b"{}")
        with pytest.raises(ValueError):
            study.report(pin)
    with pytest.raises(FileExistsError):
        study.owner(pin, confirmed=True)
    assert calls == ["heldout"]


def test_existing_legacy_run_blocks_preflight(tmp_path, monkeypatch):
    old = SimpleNamespace(BASE=tmp_path / "old")
    old.frozen = SimpleNamespace(
        BASE=tmp_path / "f",
        frozen=SimpleNamespace(BASE=tmp_path / "ff"),
        release=SimpleNamespace(BASE=tmp_path / "fr"),
    )
    archive = tmp_path / "input"
    archive.touch()
    frozen = SimpleNamespace(OFFICIAL=archive, BASE=tmp_path / "v80", old=old)
    monkeypatch.setattr(
        study, "release", SimpleNamespace(OUT=tmp_path / "v83", frozen=frozen)
    )
    monkeypatch.setattr(study, "OUT", tmp_path / "latest")
    study.unused_official()
    (old.BASE / "heldout").mkdir(parents=True)
    with pytest.raises(FileExistsError):
        study.unused_official()


def test_lock_binds_source_and_receipt(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "OUT", tmp_path)
    monkeypatch.setattr(study, "LOCK", tmp_path / "study.lock.json")
    monkeypatch.setattr(study, "sources", lambda: {"v": 1})
    dev = tmp_path / "dev/manifest.json"
    dev.parent.mkdir()
    dev.write_bytes(b"{}")
    study.release.write(
        study.LOCK, {"sources": {"v": 1}, "dev": study.release.digest(dev)}
    )
    pin = study.lock()
    dev.write_bytes(b"{ }")
    with pytest.raises(ValueError):
        study.lock(pin)
    dev.write_bytes(b"{}")
    monkeypatch.setattr(study, "sources", lambda: {"v": 2})
    with pytest.raises(ValueError):
        study.lock(pin)
