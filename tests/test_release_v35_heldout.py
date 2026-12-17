"""Reserved-split (heldout_test) branch of src/loan_v35/release.execute.

Kept outside the ``tests/test_v35*.py`` glob on purpose: that glob is part of the v3.5 source lock,
so adding a file there would change the locked digest. These tests read no real cohort.
"""

import runpy
from argparse import Namespace

import pytest

from src.loan_v3 import common, d4
from src.loan_v35 import dataset, release

helpers = runpy.run_path(str(common.ROOT / "tests/test_v35_regression.py"))
A, frame, record, ranks = (helpers[k] for k in ("A", "frame", "record", "ranks"))

PROTOCOLS = ["pilot.json", "independent.json"]


def heldout_items():
    rows = [record(d4.CREATE, 1, "x", None, "700"), record(d4.CREATE, 2, "y", None, "0"), A]
    items, design = dataset.build(frame("mock", rows))
    return items, dict(design, split="heldout_test")


def heldout_args(root, command="prepare", protocols=PROTOCOLS):
    return Namespace(
        lock_sha256=release.check(),
        command=command,
        split="heldout_test",
        exclude_protocol=list(protocols),
        root=root,
        events=None,
        encoder=None,
    )


def stub_dev_preflight(monkeypatch, verified, seen):
    original = release.execute

    def fake(args):
        if args.split == "dev" and args.command == "preflight":
            seen.append(args)
            return {"saved_results_verified": verified}
        return original(args)

    monkeypatch.setattr(release, "execute", fake)
    return original


def forbid_data(monkeypatch):
    def forbidden(*args):
        pytest.fail("A rejected reserved-split command reached the data loader")

    monkeypatch.setattr(dataset, "cohort", forbidden)


@pytest.mark.parametrize("protocols", [[], ["pilot.json"], ["a", "b", "c"]])
def test_reserved_split_needs_exactly_two_exclusion_protocols(tmp_path, monkeypatch, protocols):
    forbid_data(monkeypatch)
    with pytest.raises(ValueError, match="Reserved split"):
        release.execute(heldout_args(tmp_path, protocols=protocols))


def test_reserved_split_refuses_when_dev_is_not_verified(tmp_path, monkeypatch):
    forbid_data(monkeypatch)
    seen = []
    original = stub_dev_preflight(monkeypatch, verified=False, seen=seen)
    with pytest.raises(ValueError, match="verify 3.5 dev first"):
        original(heldout_args(tmp_path))
    (dev,) = seen
    assert (dev.split, dev.command, dev.events, dev.exclude_protocol) == ("dev", "preflight", None, [])
    assert dev.lock_sha256 == release.check() and dev.root == tmp_path


def test_reserved_split_keeps_outputs_away_from_baselines(monkeypatch):
    forbid_data(monkeypatch)
    original = stub_dev_preflight(monkeypatch, verified=True, seen=[])
    with pytest.raises(ValueError, match="separate"):
        original(heldout_args(release.previous.BASE / "elsewhere"))


def test_reserved_split_prepare_run_verify(tmp_path, monkeypatch):
    items, design = heldout_items()
    calls = []

    def cohort(source, split, exclude):
        calls.append((source, split, tuple(exclude)))
        return items, design

    monkeypatch.setattr(dataset, "cohort", cohort)
    monkeypatch.setattr(release.experiment, "rankings", lambda _: ranks)
    original = stub_dev_preflight(monkeypatch, verified=True, seen=[])
    for command in ("prepare", "run", "verify"):
        original(heldout_args(tmp_path, command=command))
    assert set(calls) == {(release.baseline.v2.ARCHIVE_LOG, "heldout_test", tuple(PROTOCOLS))}

    out = tmp_path / "heldout_test/results"
    report = common.read(out / "metrics.json")
    # Dev-only panels must never be computed on the reserved split.
    assert "synthetic" not in report and "information_limits" not in report
    assert report["design"]["split"] == "heldout_test"
    assert report["legal_accuracy"] == report["human_effect"] == "not assessed"

    with (out / "metrics.json").open("a", encoding="utf8") as stream:
        stream.write(" ")
    with pytest.raises(ValueError):
        original(heldout_args(tmp_path, command="verify"))


def test_reserved_split_run_refuses_existing_results(tmp_path, monkeypatch):
    items, design = heldout_items()
    monkeypatch.setattr(dataset, "cohort", lambda *a: (items, design))
    monkeypatch.setattr(release.experiment, "rankings", lambda _: ranks)
    original = stub_dev_preflight(monkeypatch, verified=True, seen=[])
    original(heldout_args(tmp_path, command="prepare"))
    original(heldout_args(tmp_path, command="run"))
    with pytest.raises(FileExistsError):
        original(heldout_args(tmp_path, command="run"))
