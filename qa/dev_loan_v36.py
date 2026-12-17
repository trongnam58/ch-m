"""End-to-end regression for a provisioned development environment. No reserved data."""

from argparse import Namespace
from pathlib import Path

import pytest

from src.loan_v3 import common, d4, experiment
from src.loan_v36 import release, workflow


@pytest.fixture
def run(tmp_path):
    return Namespace(
        lock_sha256=common.digest(release.LOCK),
        root=tmp_path / "d4",
        encoder=experiment.DEFAULT_ENCODER,
        events=d4.DEV_LOG,
        split="dev",
        exclude_protocol=[],
        command="prepare",
        out=tmp_path / "workflow",
    )


def test_dev_roundtrip(run):
    for command in ("prepare", "run", "verify", "preflight"):
        run.command = command
        result = release.execute(run)
        assert result["status"] == "PASS"
    assert result["paired_with_v35"] and result["saved_results_verified"]
    assert result["applications"] == 64 and result["screen_applications"] == 125
    assert result["return_controls"]["all"]["unsafe"] == 0
    assert result["r12"]["open_world"] == {"BASELESS": 91, "NOT_ACTIVATED": 34}
    assert result["r12"]["policies"]["completed"]["SATISFIED"] == 6
    assert result["r12"]["policies"]["completed"]["VIOLATION"] == 85
    assert result["legal_graph"]["components"] == 15
    assert result["legal_graph"]["mentions"] == 218


def test_workflow_roundtrip(run):
    run.command = "workflow"
    first = workflow.report(run)
    assert (run.out / "technical/review/index.html").is_file()
    run.out = Path(run.out) / "screen"
    run.command = "verify-screen"
    replay = workflow.report(run)
    assert replay["r12"] == first["r12"]
    assert replay["applications"] == 125
    assert len(common.lines(run.out / "workflow.jsonl")) == 125 * 22
    requests = common.lines(run.out / "r12_review.jsonl")
    assert len(requests) == len({r["case_id"] for r in requests}) == 91
    assert sum(r["request"] == "obtain_contact_content" for r in requests) == 6
