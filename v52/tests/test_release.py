import pytest

from v5.graph import DEV_SHA, RESERVED
from v52 import experiment, release
from v52.__main__ import main


def test_decline_implicit_access(monkeypatch):
    monkeypatch.setattr(
        release.cohort, "verify", lambda *_: pytest.fail("official access")
    )
    with pytest.raises(ValueError):
        release.load("heldout", False)
    with pytest.raises(ValueError):
        release.load("dev", True)
    with pytest.raises(ValueError):
        release.load("other", False)
    with pytest.raises(ValueError):
        main(["heldout"])
    with pytest.raises(ValueError):
        release.check("0" * 64)


def setup_official(monkeypatch, ids="sample", digest=RESERVED):
    monkeypatch.setattr(
        release.cohort,
        "verify",
        lambda packets, pin: {
            "input_sha256": RESERVED,
            "size": 512,
            "ids_digest": "sample",
        },
    )
    monkeypatch.setattr(
        release.v39,
        "dataset",
        lambda args, official: (
            {"z": []},
            {"sampled": 512, "eligible": 1, "ids_digest": ids, "split": "heldout_test"},
            digest,
        ),
    )
    monkeypatch.setattr(release.v38, "dev", lambda: {"a": ()})
    monkeypatch.setattr(release.prior, "cohort", lambda dev, logs, flag: ({"z": ()}, 0))


def test_only_verified_population_and_alias_drops(monkeypatch):
    setup_official(monkeypatch)
    logs, report = release.load("heldout", True)
    assert list(logs) == ["z"] and report["evaluated_cases"] == 1
    setup_official(monkeypatch, ids="wrong")
    with pytest.raises(ValueError):
        release.load("heldout", True)
    setup_official(monkeypatch, digest=DEV_SHA)
    with pytest.raises(ValueError):
        release.load("heldout", True)
    setup_official(monkeypatch)
    monkeypatch.setattr(release.v38, "dev", lambda: {"z": ()})
    with pytest.raises(ValueError):
        release.load("heldout", True)


def test_smoke_publication_and_tamper_detection(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "check", lambda pin: pin)
    target = tmp_path / "smoke"
    pin = "a" * 64
    experiment.run("smoke", pin, 1, False, False, target)
    assert (target / "metrics.csv").exists() and (target / "ranking.csv").exists()
    with pytest.raises(FileExistsError):
        experiment.run("smoke", pin, 1, False, False, target)
    assert experiment.run("smoke", pin, 1, False, True, target)["verified"]
    (target / "telemetry.json").write_text("{}")
    with pytest.raises(ValueError):
        experiment.run("smoke", pin, 1, False, True, target)
    with pytest.raises(ValueError):
        experiment.run("heldout", pin, 1, True, False, target)


def test_official_branch_full_replay_only_synthetic(tmp_path, monkeypatch):
    from v5.graph import CASE

    from .test_controls import trace

    setup_official(monkeypatch)
    rows = [r | {CASE: "synthetic", "_position": i} for i, r in enumerate(trace())]

    def fake_dataset(args, official):
        assert official and args.review_protocols == release.cohort.PACKETS
        return (
            {"synthetic": rows},
            {
                "sampled": 512,
                "eligible": 1,
                "ids_digest": "sample",
                "split": "heldout_test",
            },
            RESERVED,
        )

    monkeypatch.setattr(release.v39, "dataset", fake_dataset)
    monkeypatch.setattr(
        release.prior, "cohort", lambda dev, logs, flag: ({"synthetic": ()}, 0)
    )
    monkeypatch.setattr(release, "BASE", tmp_path)
    args = ["heldout", "--confirm-heldout", "--workers", "1"]
    result = main(args)
    assert result["sample"]["evaluated_cases"] == 1
    assert result["scenarios"] == 136
    assert main([*args, "--verify"])["verified"]
    with pytest.raises(FileExistsError):
        main(args)


def test_official_declines_training_alias_or_changed_commitment(monkeypatch):
    setup_official(monkeypatch)
    monkeypatch.setattr(release.prior, "cohort", lambda *a: ({}, 1))
    with pytest.raises(ValueError, match="independent"):
        release.load("heldout", True)
    setup_official(monkeypatch)
    monkeypatch.setattr(release, "bundle", lambda: {"cases": {release.key("z"): "0"}})
    with pytest.raises(ValueError, match="Training"):
        release.load("heldout", True)
    monkeypatch.setattr(release.cohort, "verify", lambda *a: {"input_sha256": DEV_SHA})
    with pytest.raises(ValueError, match="commitment"):
        release.load("heldout", True)


def test_cli_does_not_cross_scopes(monkeypatch):
    monkeypatch.setattr(
        release.cohort, "verify", lambda *a: pytest.fail("accessed population")
    )
    assert main(["check"])["heldout_read"] is False
    for args in (
        ["dev", "--confirm-heldout"],
        ["study", "--verify"],
        ["score"],
        ["check", "--gold-sha256", "fake"],
    ):
        with pytest.raises(ValueError):
            main(args)
    with pytest.raises(ValueError):
        main(["check", "--lock-sha256", "b" * 64])


def test_reject_official_without_sealed_run_on_replay(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "BASE", tmp_path)
    monkeypatch.setattr(
        release, "load", lambda *a: pytest.fail("read before verifying path")
    )
    with pytest.raises(ValueError, match="No saved run"):
        main(["heldout", "--confirm-heldout", "--verify"])
