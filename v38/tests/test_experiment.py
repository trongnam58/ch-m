import itertools
from dataclasses import replace
from io import StringIO

import pytest

from src.loan_v3 import common as c
from v38 import CODES, PLAN, engine, faults, metrics, oracle, workflow
from v38 import benchmark as bench
from v38 import comparators as comp
from v38 import model as m

from .test_objects import event, fixture


def methods():
    return comp.methods(
        engine.flat_panel, {a: dict.fromkeys(comp.VOCAB, 1.0) for a in comp.VOCAB}
    )


def test_counterfactual_same_case_distinct_proofs():
    a, b, s, *_ = fixture()
    for terms, channel, shift in itertools.product((0, 12), PLAN["channels"], (0, 1)):
        end = replace(event(7, m.CANCEL, "a"), time=s.time + 30 * m.DAY + shift)
        log = (replace(a, terms=terms), b, s, end)
        obj = engine.object_panel(log, channel)
        assert obj["R16"]["status"] == ("SATISFIED" if not shift else "VIOLATION")
        assert {k: v["status"] for k, v in obj.items()} == oracle.clean_labels(log)
        assert engine.object_panel(tuple(reversed(log)), channel) == obj
        swapped = (*log[:2], replace(s, act=m.ONLINE), end)
        assert engine.object_panel(swapped, channel)["R18"]["n"] == int(
            channel == "either"
        )
    mixed = (a, b, replace(s, time=a.time - 1))
    assert engine.object_panel(mixed)["R18"]["status"] == "CONFLICT"
    with pytest.raises(ValueError):
        oracle.clean_labels(mixed)


@pytest.mark.parametrize("fault", PLAN["faults"])
def test_interventions(fault):
    rows = fixture()
    positions = {e.pos for e in faults.eligible(rows, fault)}
    view = faults.apply(rows, fault, positions)
    assert view != rows and rows == fixture()
    assert set(bench.predict(view, methods())) == set(PLAN["methods"])
    with pytest.raises(ValueError):
        faults.apply(rows, fault, {-99})
    if fault == "E05":
        assert engine.object_panel(view) == engine.object_panel(rows)
        assert oracle.surviving(rows, view)["R04"]
    if fault in {"E10", "E06"}:
        assert engine.object_panel(view)["R18"]["status"] == "CONFLICT"
    if fault == "E02":
        assert not view
    if fault == "E04":
        assert (
            engine.object_panel(faults.apply(rows, fault, {2}))["R05"]["status"]
            == "UNKNOWN"
        )
    if fault == "E01":
        assert (
            oracle.surviving(rows, view)["R04"]
            and not oracle.surviving(rows, view)["R18"]
        )


def test_masks_nested_reproducible():
    logs = {str(i): fixture() for i in range(18)}
    variants = list(faults.scenarios(logs))
    assert len(variants) == 301 and variants == list(
        faults.scenarios(dict(reversed(list(logs.items()))))
    )
    last = {}
    for label, masks, total, selected in variants[1:]:
        fault, mode, rate, seed = label.split("/")
        ids = {(cid, i) for cid, subset in masks.items() for i in subset}
        assert len(ids) == selected == (int(rate) * total + 50) // 100
        assert last.get((fault, mode, seed), set()) <= ids
        last[fault, mode, seed] = ids
    assert last["E01", "MCAR", "381"] != last["E01", "MAR", "381"]


def test_blind_order_and_rank():
    xs = fixture()
    input_events = faults.apply(xs, "E03", {2})
    public = []

    def spy(rows):
        public.append(rows)
        return engine.object_panel(rows), comp.ranked(rows)

    result = bench.predict(input_events, dict.fromkeys(PLAN["methods"], spy))
    assert result["B6"][1][2] == ["b", "a"]
    assert all(row.pos == i for i, row in enumerate(public[0]))
    assert all(row.offer is None for row in public[0] if row.act == m.SENT)
    altered = tuple(replace(e, pos=e.pos + 1500) for e in reversed(input_events))
    bench.predict(altered, dict.fromkeys(PLAN["methods"], spy))
    assert len(set(public)) == 1
    assert metrics.document_cost(xs, {2}, result["B6"][1])["opened"] == 2
    with pytest.raises(ValueError, match="proof"):
        bench.predict(input_events, methods() | {"B7": lambda x: ({}, {})})
    with pytest.raises(ValueError):
        bench.predict(xs, {})
    # Changing a hidden answer cannot change what a model receives.
    decoy = tuple(replace(e, offer="b") if e.act == m.SENT else e for e in xs)
    assert bench.predict(faults.apply(decoy, "E03", {2}), methods()) == bench.predict(
        input_events, methods()
    )


def test_full_synthetic_paired():
    def run():
        stream = StringIO()
        out = bench.evaluate(
            {"x": fixture(), "y": fixture()}, methods(), "full", stream
        )
        return out, stream.getvalue()

    result, ledger = run()
    assert run() == (result, ledger)
    assert len(result["scenarios"]) == 301
    assert result["paired"]["primary"]["B5_only"] == 2
    assert result["scenarios"]["clean"]["all"]["B6"]["wrong"] == 0
    assert result["scenarios"]["clean"]["all"]["B4"]["wrong"] == 0
    assert result["scenarios"]["clean"]["all"]["B3"]["wrong"] == 8


def test_scoring_missing_and_zero():
    assert metrics.summary({})["coverage"] is None
    labels = oracle.clean_labels(fixture())
    ref = oracle.surviving(fixture(), fixture())
    p = dict.fromkeys(CODES, "UNKNOWN")
    x = metrics.summary(metrics.score(labels, p, ref, labels))
    assert (
        x["avoidable"] == 2 and x["coverage"] == 0 and x["conditional_accuracy"] is None
    )
    p.update(R04="VIOLATION", R05="SATISFIED")
    x = metrics.summary(metrics.score(labels, p, ref, labels))
    assert (
        x["unsafe_per_claim"] == 1
        and x["unverified_pass_rate"] == 1
        and x["avoidable"] == 1
    )
    assert metrics.paired([], {})["primary"]["two_sided_p"] is None
    assert metrics.paired([(True, False)] * 9, {"a": [1, 1], "b": [1]})["secondary"][
        "paired_bootstrap_95"
    ] == [1, 1]
    with pytest.raises(ValueError):
        metrics.score(labels, p | {"R04": "OTHER"}, ref, labels)
    with pytest.raises(ValueError):
        metrics.score(labels, {}, ref, labels)


def test_queue_and_conflict():
    log = fixture()
    data = workflow.workflow({"x": log}, "sha")
    assert len(data["cases.jsonl"]) == 2
    assert data["summary.json"]["channels"][m.MAIN]["evidence"]["precision"] == 1
    assert any(len(q["items"]) > 1 for q in data["queue.jsonl"])
    assert all(rec["legal_verdict"] is None for rec in data["cases.jsonl"])
    bad = faults.apply(log, "E03", {2})
    row = workflow.inspect("x", bad, m.MAIN, "sha")
    assert any(q["scope"] == "event" for q in workflow.queue(row))


def test_data_and_source_integrity(tmp_path):
    import pandas as pd

    xs = fixture()
    frame = pd.DataFrame([e.raw() | {m.wf.CASE: "test"} for e in xs])
    file = tmp_path / "case.parquet"
    frame.to_parquet(file)
    loaded = m.load(file, c.digest(file), ["test"])
    assert loaded["test"] == xs
    with pytest.raises(ValueError):
        m.load(file, "0")
    with pytest.raises(ValueError):
        m.load(file, c.digest(file), ["test", "other"])
    assert m.number(True) is None and m.number("nan") is None and m.number([]) is None
    with pytest.raises(ValueError):
        m.parse(1, {})
    assert m.parse(1, {m.wf.TIME: "2000-01-01", m.wf.ACT: "x"}).time is None
    with pytest.raises(ValueError):
        m.activities("a", "unknown")
    (tmp_path / "constraint_ast.py").write_bytes(b"raise RuntimeError")
    with pytest.raises(ValueError, match="fingerprint"):
        comp.upstream(tmp_path)


@pytest.mark.skipif(
    not comp.DEFAULT.exists(), reason="external upstream clone not available"
)
def test_real_pinned_control():
    github = comp.upstream()
    assert github(fixture())["R05"]["status"] == "SATISFIED"
    assert set(github(())) == set(CODES)
