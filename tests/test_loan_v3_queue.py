"""Queue checks use disposable v2 experiments. No real cases or model are required."""

from argparse import ArgumentParser
from collections import Counter

import pandas as pd
import pytest

from scripts.run_loan_compliance import main as v2
from src.evaluation import loan_compliance as loan
from src.loan_v3 import common, queue


def run(source, dest):
    parser = ArgumentParser()
    queue.register(parser.add_subparsers())
    args = parser.parse_args(["queue", "--run", str(source), "--out", str(dest)])
    args.handler(args)


@pytest.fixture()
def experiment(tmp_path):
    data = []
    for case, kind in (
        ("application_A", "New credit"),
        ("application_B", "Limit raise"),
    ):
        for owner, act, minute, eid, score in (
            (None, "O_Create Offer", 1, "x", 0),
            ("x", "O_Created", 2, "created-x", None),
            (None, "O_Create Offer", 3, "y", 600),
            ("y", "O_Created", 4, "created-y", None),
            (None, "W_Validate application", 5, "</script><script>unexpected()", None),
            ("x", "O_Accepted", 6, "ac", None),
        ):
            data.append(
                [
                    case,
                    owner,
                    act,
                    pd.Timestamp("2016-01-01T00:00:00Z") + pd.Timedelta(minutes=minute),
                    eid,
                    "complete",
                    score,
                    kind,
                ]
            )
    path = tmp_path / "events.parquet"
    pd.DataFrame(
        data, columns=[*loan.COLUMNS, "CreditScore", "case:ApplicationType"]
    ).to_parquet(path)
    source = tmp_path / "v2"
    v2(["experiment", "--events", str(path), "--out", str(source)])
    return source


def test_queue_preserves_units_signals_and_exact_review_tasks(experiment, tmp_path):
    dest = tmp_path / "output"
    baseline = {k: common.digest(experiment / k) for k in queue.FILES}
    run(experiment, dest)
    assert baseline == common.verify(dest, "queue", queue.OUTPUTS)["inputs"]
    assert baseline == {k: common.digest(experiment / k) for k in queue.FILES}
    stats = common.read(dest / "summary.json")
    assert stats["applications"] == 2 and stats["offers"] == 4
    assert stats["by_status"] == {"REVIEW": 24} and stats["legal_decisions_added"] == 0
    assert stats["signals"] == {"ZERO": 2}
    assert stats["mapping_roles"] == 11 and stats["mapping_contexts"] == 22
    assert stats["distinct_case_events_for_linkage"] == 2
    assert stats["grouped_tasks"] < stats["original_tasks"]
    rows = common.lines(experiment / "expert.jsonl")
    expected = Counter(
        (i, j, common.encode(task))
        for i, row in enumerate(rows, 1)
        for j, task in enumerate(row["review_tasks"])
    )
    found = Counter()
    for c in common.lines(dest / "queue.jsonl"):
        assert c["assistance"][0]["confirmed"] == "x"
        for o in c["offers"]:
            assert {v["clause"] for v in o["components"]} == set(queue.PARTS)
            for v in o["components"]:
                source = rows[v["expert_line"] - 1]
                assert source["offer_id"] == o["offer_id"]
                assert source["status"] == v["status"]
                if v["clause"] in ("Art14(1)", "Art11(1)"):
                    assert not v["observed_controls"] and v["review_request"]
        for task in c["tasks"]:
            for t in task["targets"]:
                found[t["line"], t["task_index"], common.encode(task["request"])] += 1
                assert rows[t["line"] - 1]["case_id"] == c["case_id"]
    assert expected == found
    html = (dest / "index.html").read_text(encoding="utf8")
    assert "unexpected()" in html and "</script><script>" not in html
    with pytest.raises(FileExistsError):
        run(experiment, dest)


def test_event_fields_do_not_leak_a_reviewed_owner():
    node = {
        "label": "Event",
        "event_id": "abc",
        "activity": "O_Create Offer",
        "timestamp": "2016-01-01T08:00:00.000000001+07:00",
        "lifecycle": "complete",
        "raw_offer_id": None,
        "source_offer": None,
        "quality": {"owner_candidates": ["secret"]},
        "link_basis": "secret",
    }
    (event,) = queue.event_rows(
        {"event:abc": node, "offer:secret": {"label": "Offer", "offer_id": "secret"}}
    )
    assert event["raw_offer_id"] is event["offer_id"] is None
    assert event["time"] == "2016-01-01T01:00:00.000000001+00:00"
    assert "secret" not in common.encode(event)
    with pytest.raises(ValueError):
        queue.event_rows({"event:x": dict(node, timestamp="2016-01-01")})


def test_bad_v2_input_does_not_publish_partial_queue(experiment, tmp_path):
    dest = tmp_path / "output"
    from argparse import Namespace

    with pytest.raises(ValueError, match="fingerprint"):
        queue.run(Namespace(run=experiment, out=dest, experiment_sha256="0" * 64))
    assert not dest.exists()
    for name in queue.FILES[:-1]:
        path = experiment / name
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError, match="SHA-256"):
            run(experiment, dest)
        assert not dest.exists()
        path.write_bytes(original)


def test_dossier_alignment_and_no_missing_observation_nodes(experiment):
    _, meta = queue.verified_inputs(experiment)
    graph = common.lines(experiment / "context.jsonl")[0]
    case = common.lines(experiment / "expert.cases.jsonl")[0]
    units = [
        (n, r)
        for n, r in enumerate(common.lines(experiment / "expert.jsonl"), 1)
        if r["case_id"] == case["case_id"]
    ]
    with pytest.raises(ValueError, match="duplicated"):
        queue.project(graph, case, units[:-1], meta)
    with pytest.raises(ValueError, match="Mismatched"):
        queue.project(graph, dict(case, case_id="wrong"), units, meta)
    case["offers"][0]["observations"]["creation_seen"]["event_nodes"].append("x")
    with pytest.raises(ValueError, match="Unknown observation"):
        queue.project(graph, case, units, meta)


def test_local_file_reader_large_queue(experiment, tmp_path, monkeypatch):
    monkeypatch.setattr(queue, "INLINE_LIMIT", 0)
    run(experiment, tmp_path / "output")
    page = (tmp_path / "output" / "index.html").read_text(encoding="utf8")
    assert '"inline":null' in page and "crypto.subtle.digest" in page
    assert "unexpected()" not in page
