"""Batch authorization and dev receipt checks with synthetic data only."""

import json
from dataclasses import replace

import pytest

from v5.graph import CASE
from v82.samples import fixture
from v83 import release
from v84.service import Audience
from v85 import baseline
from v86 import __main__ as cli
from v86 import acquisition, workflow


def grant(rows):
    from v60.policy import Grant
    from v80.core import Case

    graph = Case(rows).graph
    codes = frozenset(graph.rules)
    scope = Grant(
        graph.case, "auditor", "audit", True, False, False, frozenset(graph.ids)
    )
    return workflow.Access(
        Audience(
            "P001",
            scope,
            "permitted",
            codes,
            codes,
            frozenset({"activity", "predicate", "lifecycle"}),
        ),
        True,
    )


def test_one_viewer_batch_and_uncharged_denials():
    rows = fixture()[:-2]
    other = [{**e, CASE: "OTHER"} for e in rows]
    logs = {"SYNTHETIC": rows, "OTHER": other}
    a, b = grant(rows), grant(other)
    result = workflow.batch(logs, [a, b], now=1, budget=100, opening=2, goal="cases")
    assert result["kind"] == "batch"
    assert result["schedule"]["all_review"] == 2
    assert result["schedule"]["spent"] == 4 + sum(
        len(w["cards"]) for w in result["worklists"]
    )
    assert [w["assignment"] for w in result["worklists"]] == [1, 2]
    assert "SYNTHETIC" not in json.dumps(result)
    for denied in (
        a,
        replace(b, derived=False),
        replace(b, audience=replace(b.audience, subject="other")),
    ):
        assert workflow.batch(logs, [a, denied], now=1, budget=100, goal="cases") == {
            "kind": "withheld"
        }


def test_only_assigned_can_open_each_case():
    rows = fixture()[:-2]
    a = grant(rows)
    records = {a.audience.grant.case: rows}
    result = workflow.batch(records, [a], now=1, budget=1, opening=1, goal="flags")
    assert result["schedule"]["spent"] == 0 and result["worklists"] == []
    assert workflow.batch({}, [a], now=1, budget=20, goal="cases") == {
        "kind": "withheld"
    }


def test_fit_never_trains_on_held_fold_or_source_masks():
    from research.bpic85_review.replay import SOURCES, Trial

    def trial(fold, family, n):
        outcomes = {s: {"joint": n, "queue_fit": 0} for s in SOURCES}
        return Trial(fold, (family, 1, 10), "tie", (True,) * 6, {}, outcomes)

    model = acquisition.fit(
        [trial(1, "event", 3), trial(0, "event", 30), trial(1, "source", 50)], 0
    )
    assert model["*"]["origin"] == 3 and model["*"]["origin_n"] == 1
    assert acquisition.choose(
        (True,) * 6, model, prices={"work": 2, "application": 1}, remaining=2
    ) == ("application", 3)


def test_receipt_detects_mismatched_model_or_report(tmp_path, monkeypatch):
    stamp = {"split": "dev"}
    models = [{}] * 5
    paired = {"case_views": 1, "results": {}, "models": models}
    metrics = {"case_views": 1, "replay": {}, "paired_sha256": baseline.digest(paired)}
    release.write(tmp_path / "metrics.json", metrics)
    release.write(tmp_path / "models.json", models)
    (tmp_path / "REPORT.md").write_bytes(b"ok")
    monkeypatch.setattr(cli.report, "render", lambda _: "ok")
    release.write(
        tmp_path / "manifest.json",
        {**stamp, "files": {n: release.digest(tmp_path / n) for n in cli.FILES}},
    )
    assert cli.verify(tmp_path, stamp) == (metrics, models)
    (tmp_path / "models.json").write_bytes(b"[]")
    with pytest.raises(ValueError):
        cli.verify(tmp_path, stamp)


def test_rejected_identifier_and_scope_in_grant():
    with pytest.raises(ValueError):
        cli.parse_grant({"audience": {}, "can_read_all": True})
