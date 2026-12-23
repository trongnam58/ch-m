"""Hypotheses and report: read only the metrics, and say failed when failed."""

import pytest

from openlaw import __main__ as cli
from openlaw import measure, protocol, report
from openlaw.layer import DEPENDS, HOLDS, LOG_ONLY


@pytest.fixture
def metrics():
    counts = dict.fromkeys(measure.COUNTS, 10)
    rates = measure.rates(counts)
    ci = {f"{HOLDS} wrong": [0.0, 0.01], f"{DEPENDS} wrong": [0.0, 0.02], f"{LOG_ONLY} wrong": [0.5, 1.0]}
    ci |= {f"{HOLDS} added": [0.0, 0.005], f"{DEPENDS} added": [0.0, 0.005]}
    scopes = {s: {"counts": counts, "rates": rates, "intervals": dict(ci)} for s in protocol.EVERY}
    order = {
        "pairs": 10, "settled": 5, "first": 8, "asked": [["Q2", 7], ["Q1", 10]],
        "violations": 4, "violations under every reading": 1,
    }  # fmt: skip
    m = {"scopes": scopes, "order": order, "audit": {"split": "dev"}}
    return m | {"checks": protocol.judge(m)}


def test_the_limits_themselves_pass(metrics):
    assert [c["ok"] for c in metrics["checks"]] == [True] * 5


@pytest.mark.parametrize(
    ("at", "scope", "name", "value"),
    [
        (0, "rights", f"{HOLDS} wrong", [0.0, 0.0101]),
        (1, "clean", f"{DEPENDS} wrong", None),
        (2, "common", f"{LOG_ONLY} wrong", [0.49, 1.0]),
        (4, "extended", f"{DEPENDS} added", [0.0, 0.0051]),
    ],
)
def test_one_situation_over_the_limit_fails_the_hypothesis(metrics, at, scope, name, value):
    metrics["scopes"][scope]["intervals"][name] = value
    checks = protocol.judge(metrics)
    assert [i for i, c in enumerate(checks) if not c["ok"]] == [at]
    assert "không đạt" in report.markdown(metrics | {"checks": checks})


def test_few_questions_must_settle_most(metrics):
    metrics["order"]["first"] = 7  # 70% of all pairs, but only 2 of the 5 that were open
    assert not protocol.judge(metrics)[3]["ok"]


def test_the_report_says_the_readings_are_unconfirmed(metrics):
    text = report.markdown(metrics)
    assert "chưa có chuyên gia xác nhận" in text and "50,0%" in text


def test_external_runs_once_and_needs_the_result_of_v90(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "RESULTS", tmp_path)
    monkeypatch.setattr(cli.output, "RESULTS", tmp_path / "v90")
    with pytest.raises(SystemExit, match="--events"):
        cli.main(["external"])
    with pytest.raises(SystemExit, match="v9.0"):
        cli.main(["external", "--events", "x.parquet"])
    monkeypatch.setattr(cli, "_published", lambda split: {})
    with pytest.raises(SystemExit, match="dev"):
        cli.main(["external", "--events", "x.parquet"])
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev" / "metrics.json").write_text('{"audit": {"openlaw": "older"}}', encoding="utf-8")
    with pytest.raises(SystemExit, match="dev"):
        cli.main(["external", "--events", "x.parquet"])
    (tmp_path / "external").mkdir()
    (tmp_path / "external" / "metrics.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="một lần"):
        cli.main(["external", "--events", "x.parquet"])


def test_graph_mode_writes_the_graph(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "RESULTS", tmp_path)
    assert cli.main(["graph", "--rule", "R15"]) == 0
    assert (tmp_path / "graph.json").exists() and "Art14(1)" in capsys.readouterr().out
