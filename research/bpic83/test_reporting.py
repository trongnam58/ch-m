"""No D4 access. Official receipts here exist only under pytest temporary paths."""

import csv
import json

import pytest

from . import audit, check, inputs, pilot, report, tables


def dummy_receipts(path):
    identity = {"source_sha256": inputs.SOURCE, "dev_manifest": inputs.DEV}
    for state, file in (("started", "attempt"), ("completed", "completed")):
        payload = identity | {"state": state}
        if state == "completed":
            payload["manifest"] = "1" * 64
        (path / f"official-{file}.json").write_text(
            json.dumps(payload), encoding="utf8"
        )


def test_owner_receipt_required(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs.release, "OUT", tmp_path)
    monkeypatch.setattr(
        inputs.release, "inspect", lambda *a, **k: pytest.fail("Attempted inspection")
    )
    monkeypatch.setattr(
        inputs.release, "experiment", lambda *a, **k: pytest.fail("Attempted a run")
    )
    with pytest.raises(FileNotFoundError):
        report.main(["--completed-d4"])
    assert not list(tmp_path.iterdir())
    dummy_receipts(tmp_path)
    assert inputs.check_receipt(tmp_path, "heldout") == "1" * 64
    (tmp_path / "official-failed.json").touch()
    with pytest.raises(ValueError, match="failed"):
        report.main(["--completed-d4"])
    assert inputs.check_receipt(tmp_path, "dev") == inputs.DEV


@pytest.mark.parametrize(
    "file,field,value",
    [
        ("attempt", "source_sha256", "x" * 64),
        ("attempt", "state", "completed"),
        ("completed", "dev_manifest", "0" * 64),
        ("completed", "state", "started"),
        ("completed", "manifest", "z" * 64),
        ("completed", "manifest", None),
    ],
)
def test_bad_receipt(tmp_path, file, field, value):
    dummy_receipts(tmp_path)
    p = tmp_path / f"official-{file}.json"
    p.write_text(json.dumps(inputs.read(p) | {field: value}), encoding="utf8")
    with pytest.raises(ValueError, match="completed owner"):
        inputs.check_receipt(tmp_path, "heldout")


def test_export_defaults_to_dev(monkeypatch):
    seen = []
    monkeypatch.setattr(report, "export", seen.append)
    report.main([])
    assert seen == ["dev"]
    with pytest.raises(SystemExit):
        report.main(["--completed"])
    assert seen == ["dev"]


def test_no_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "RESULTS", tmp_path)
    monkeypatch.setattr(report, "verified", lambda split: {"manifest": inputs.DEV})
    dest = tmp_path / "dev"
    dest.mkdir()
    page = dest / "index.html"
    page.write_bytes(b"original")
    (dest / "analysis.json").write_text(
        json.dumps(
            {
                "cohort": "dev",
                "manifest": inputs.DEV,
                "source_sha256": inputs.SOURCE,
                "files": {"index.html": inputs.release.digest(page)},
            }
        )
    )
    report.export("dev")
    page.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="changed"):
        report.export("dev")
    assert page.read_bytes() == b"unexpected"


def test_cluster_delta():
    assert audit.paired_delta({}) is None
    assert audit.paired_delta({"a": [[0, 0, 0], [0, 0, 0]]}) is None
    assert audit.paired_delta({"a": [[1, 0, 0], [0, 0, 1]]}) == [1, 1]
    assert audit.paired_delta(
        {"a": [[1, 0, 1], [1, 0, 1]], "b": [[2, 0, 1], [2, 0, 1]]}
    ) == [0, 0]


def test_csv_and_denominators(tmp_path):
    path = tmp_path / "stats.csv"
    tables.csv_file(path, [{"a": None}, {"a": 0, "b": 1}])
    with path.open(encoding="utf-8-sig", newline="") as f:
        assert list(csv.DictReader(f)) == [{"a": "", "b": ""}, {"a": "0", "b": "1"}]
    with pytest.raises(FileExistsError):
        tables.csv_file(path, [{"unrelated": 1}])
    with pytest.raises(ValueError, match="denominator"):
        list(
            tables.performance(
                {},
                {
                    "positives": 3,
                    "methods": {tables.ARMS[0]: {"tp": 1, "fp": 1, "fn": 1}},
                },
            )
        )
    assert report.percent(None) == "—"
    assert report.effect(None, None) == "Không xác định"


def test_loss_aggregate():
    counts = {"correct": 3, "wrong": 1, "abstain": 1}
    partition = {
        "arms": dict.fromkeys(("v82", "possible_orphan", "any_orphan"), counts)
    }
    rate = dict.fromkeys(("all", "absent", "retained"), partition)
    rows = list(
        tables.loss_totals({"sensitivity": {"origin": {"5": rate, "10": rate}}})
    )
    assert len(rows) == 9
    assert all(
        r["visits"] == 10 and r["coverage"] == 0.8 and r["error_given_return"] == 0.25
        for r in rows
    )


def test_object_probes():
    probes = audit.object_probes(
        lambda x: dict.fromkeys(("R05", "R07", "R09", "R16"), "SATISFIED")
    )
    assert len(probes) == 8 and sum(p["same_offer"] for p in probes) == 4
    assert all(p["kg"] == p["sql"] == p["expected"] for p in probes)


def test_pilot_aggregate():
    def arm(x):
        values = {"exact": x, "ms": 1000, "exact_per_hour": 3600 * x}
        return {
            "equal_task": values,
            "equal_person": values,
            "raw": {"false_closure_rate": None, "false_satisfaction_rate": 0.25},
        }

    delta = {"exact": 0.25, "ms": 0, "exact_per_hour": 900}
    group = {
        "log": arm(0.25),
        "assisted": arm(0.5),
        "delta_equal_task": delta,
        "delta_equal_person": delta,
    }
    result = {
        "strata": dict.fromkeys(("dev", "synthetic"), group),
        "private": "DO_NOT_EXPORT",
    }
    rows = list(pilot.aggregate(result))
    assert len(rows) == 16 and "DO_NOT_EXPORT" not in str(rows)
    assert [
        (r["stratum"], r["weighting"], r["metric"], r["assisted_minus_log"])
        for r in rows
        if r["primary"]
    ] == [("dev", "equal_task", "exact", 0.25)]
    assert all(
        r["assisted_minus_log"] is None
        for r in rows
        if r["metric"] == "false_closure_rate"
    )
    delta["ms"] = 2
    with pytest.raises(ValueError):
        list(pilot.aggregate(result))


def test_plan_is_read_only(monkeypatch):
    grant = {
        "testers": ["a"],
        "readers": ["b", "c"],
        "judge": "d",
        "approved": False,
        "tasks": [0],
    }
    monkeypatch.setattr(pilot.study, "proposal", lambda *a, **k: grant.copy())
    assert (
        pilot.confirm_plan(grant, {}, None)["approved"] is False
        and not grant["approved"]
    )
    with pytest.raises(ValueError):
        pilot.confirm_plan(grant | {"approved": 1}, {}, None)
    with pytest.raises(ValueError):
        pilot.confirm_plan(grant | {"tasks": []}, {}, None)


def test_supplement_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "HERE", tmp_path)
    monkeypatch.setattr(check, "files", lambda: {"guide.md": "original"})
    p = tmp_path / "analysis.lock.json"
    p.write_text(json.dumps(check.files()))
    check.verify()
    p.write_text("{}")
    with pytest.raises(ValueError, match="guide.md"):
        check.verify()


@pytest.mark.skipif(
    not (inputs.release.OUT / "dev" / "manifest.json").is_file(),
    reason="local verified dev outputs required",
)
def test_real_dev_export(tmp_path):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.text import Text

    from .figures import figures

    data = inputs.verified("dev")
    tables.export_tables(tmp_path, data)
    assert len(list(tmp_path.glob("*.csv"))) == 12
    assert len(list(tables.ablations(data["stress"]))) == 56
    assert "+10.86" in report.summary(data)
    for name, fig in figures(data):
        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        for t in fig.findobj(Text):
            if (
                not t.get_text()
                or not t.get_visible()
                or t
                in [
                    item
                    for ax in fig.axes
                    for item in ax.get_xticklabels() + ax.get_yticklabels()
                ]
            ):
                continue
            bounds = t.get_window_extent(canvas.get_renderer())
            assert (
                min(bounds.x0, bounds.y0) >= -1
                and bounds.x1 <= fig.bbox.width + 1
                and bounds.y1 <= fig.bbox.height + 1
            ), (name, t.get_text(), bounds)
    data["edges"]["groups"]["one_ambiguous"]["mlp_minus_recent"] = None
    assert "Không xác định" in report.summary(data)
