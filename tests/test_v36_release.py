from argparse import Namespace
from pathlib import Path

import pytest

from scripts import run_loan_v36 as cli
from src.loan_v3 import common
from src.loan_v36 import release


def args(root, **kw):
    return Namespace(
        **(
            {
                "command": "prepare",
                "root": root,
                "encoder": None,
                "split": "heldout_test",
                "events": None,
                "exclude_protocol": [Path("a"), Path("b")],
                "lock_sha256": "f" * 64,
            }
            | kw
        )
    )


def test_missing_pin_forbidden_before_read(monkeypatch, tmp_path):
    monkeypatch.setattr(release.dataset, "cohort", lambda *a: pytest.fail("read data"))
    with pytest.raises(ValueError, match="external"):
        release.execute(args(tmp_path, lock_sha256=None))
    with pytest.raises(SystemExit):
        cli.main(["preflight"])


def test_wrong_external_pin():
    with pytest.raises(ValueError, match="external"):
        release.check("0" * 64)


@pytest.mark.parametrize("change", [[], [Path("x")], [Path("x"), Path("x")]])
def test_two_distinct_exclusion_protocols(change, tmp_path, monkeypatch):
    monkeypatch.setattr(release, "check", lambda p: p)
    monkeypatch.setattr(release.dataset, "cohort", lambda *a: pytest.fail("read data"))
    with pytest.raises(ValueError, match="exclusion"):
        release.execute(args(tmp_path, exclude_protocol=change))


def test_no_reserved_loading_before_saved_dev(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "check", lambda p: p)
    monkeypatch.setattr(release.dataset, "cohort", lambda *a: pytest.fail("read data"))
    monkeypatch.setattr(
        release, "preflight", lambda *a: {"saved_results_verified": False}
    )
    with pytest.raises(ValueError, match="dev"):
        release.execute(args(tmp_path))


def test_no_overwriting_baseline(monkeypatch):
    monkeypatch.setattr(release, "check", lambda p: p)
    with pytest.raises(ValueError, match="baseline"):
        release.execute(args(release.frozen.BASE / "v36"))


def test_heldout_mock_replay_and_tamper(tmp_path, monkeypatch):
    import runpy

    builder = runpy.run_path(str(common.ROOT / "tests/test_release_v35_heldout.py"))
    items, design = builder["heldout_items"]()
    monkeypatch.setattr(release, "check", lambda p: p)
    monkeypatch.setattr(
        release, "preflight", lambda *a: {"saved_results_verified": True}
    )
    monkeypatch.setattr(release.dataset, "cohort", lambda *a: (items, design))
    monkeypatch.setattr(release.experiment, "rankings", lambda *a: builder["ranks"])
    for cmd in ("prepare", "run", "verify"):
        release.execute(args(tmp_path, command=cmd))
    out = tmp_path / "heldout_test/results"
    assert "synthetic" not in common.read(out / "metrics.json")
    with pytest.raises(FileExistsError):
        release.execute(args(tmp_path, command="run"))
    with (out / "return_controls.jsonl").open("a") as stream:
        stream.write(" ")
    with pytest.raises(ValueError):
        release.execute(args(tmp_path, command="verify"))


def test_source_manifest_has_runtime_and_tests():
    files = release.sources()["sources_lf"]
    assert {
        "src/loan_v36/screen.py",
        "requirements-loan-neural.txt",
        "tests/test_release_v35_heldout.py",
        "tests/test_v36_release.py",
        "src/preprocessing/extract_process_schema.py",
    } <= set(files)
    assert not any(name.startswith("results/") for name in files)


def test_no_credentials_cross_provider(monkeypatch):
    from src.evaluation import real_llm_client as client

    with pytest.raises(ValueError):
        client.key_vars_for("https://api.groq.com.invalid/v1")
    with pytest.raises(ValueError):
        client.key_vars_for("https://api.openai.com/v1", "GROQ_API_KEY")
    monkeypatch.setattr(client, "_resolve_api_key", lambda *a: "sample")
    monkeypatch.setattr(
        client, "_collect_env_map", lambda: pytest.fail("unrequested credentials")
    )
    assert client._resolve_api_keys(base_url="https://api.groq.com/v1") == [
        ("GROQ_API_KEY", "sample")
    ]
