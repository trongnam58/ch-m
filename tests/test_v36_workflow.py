from argparse import Namespace

import pandas as pd
import pytest

from qa import package_loan_v36 as package
from scripts import run_loan_v36 as cli
from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from src.loan_v36 import release, screen, workflow


def test_pack_is_order_independent():
    assert package.pack({"b": b"2", "a": b"1"}) == package.pack({"a": b"1", "b": b"2"})


def test_workflow_screen_integrity(monkeypatch, tmp_path):
    monkeypatch.setattr(release, "check", lambda p: p)
    events = tmp_path / "log.parquet"
    pd.DataFrame(
        [
            {
                wf.CASE: "1",
                wf.ACT: "W_Call after offers",
                wf.TIME: "2025-02-01T00:00:00Z",
                d4.LIFE: "start",
            },
            {
                wf.CASE: "1",
                wf.ACT: "A_Validating",
                wf.TIME: "2025-02-01T00:01:00Z",
                d4.LIFE: "complete",
            },
        ]
    ).to_parquet(events)
    out = tmp_path / "review"
    argv = ["--events", str(events), "--out", str(out), "--lock-sha256", "a" * 64]
    assert cli.main(["screen", *argv]) == 0
    assert cli.main(["screen", *argv]) == 1
    assert cli.main(["verify-screen", *argv]) == 0
    assert len(common.lines(out / "workflow.jsonl")) == 22
    (request,) = common.lines(out / "r12_review.jsonl")
    assert (
        request["observed_stage"] == "initiated" and request["legal_status"] == "REVIEW"
    )
    assert request["request"] == "obtain_completed_contact_record_and_content"
    assert common.read(out / "coverage.json")["r12"]["changed_vs_any"] == 1
    path = out / "workflow.jsonl"
    path.write_text(
        path.read_text(encoding="utf8").replace("VIOLATION", "OK"), encoding="utf8"
    )
    assert cli.main(["verify-screen", *argv]) == 1
    manifest = out / "manifest.json"
    data = common.read(manifest)
    data["files"][path.name] = common.digest(path)
    manifest.write_text(common.encode(data), encoding="utf8")
    with pytest.raises(ValueError, match="replay differs"):
        workflow.report(
            Namespace(
                command="verify-screen", out=out, events=events, lock_sha256="a" * 64
            )
        )


def test_validation_rejects_empty_frame_and_duplicate_records():
    with pytest.raises(ValueError, match="Missing application"):
        list(screen.rows(pd.DataFrame()))
    with pytest.raises(ValueError, match="Incomplete"):
        screen.summary([])
    row = list(screen.rows(pd.DataFrame([{wf.ACT: "A_Validating", wf.CASE: "x"}])))
    with pytest.raises(ValueError, match="Duplicate"):
        screen.summary(row + row)


def test_drift_in_frozen_sources_rejected(tmp_path, monkeypatch):
    path = tmp_path / "lock.json"
    common.dump(path, {"sources_lf": {}})
    monkeypatch.setattr(release, "LOCK", path)
    with pytest.raises(ValueError, match="source or protocol"):
        release.check(common.digest(path))


def test_no_unrelated_ambiguity_on_untriggered_call():
    row = next(
        r
        for r in screen.rows(pd.DataFrame([{wf.ACT: screen.CALL, wf.CASE: "x"}]))
        if r["rule_id"] == "R12"
    )
    assert row[wf.CHANNELS[0]]["open_world"] == "NOT_ACTIVATED"
    assert screen.referral(row) is None
