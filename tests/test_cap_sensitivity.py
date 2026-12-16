from itertools import permutations
import json

import pandas as pd
import pytest

from scripts.run_cap_conformance import decl_line, _scoped
from scripts.snapshot_cap_predictions import snapshot
from scripts.split_cap_sheet import make_batches, render_batch
from src.evaluation.cap_conformance import best_gold_match
from src.evaluation.cap_scoring import compare_ast
from src.evaluation.order_sensitivity import rule_bounds
from src.evaluation.output_invariants import check_conformance, check_outputs, check_scores
from src.symbolic.declare4py_verifier import Declare4Py


def rule(tpl="Response", **fields):
    return {"article_id": "case", "template_name": tpl, "activation_activity": "A", "target_activity": "B", **fields}


def test_calendar_and_elapsed_units():
    assert compare_ast(rule(time_max=1), rule(time_max=24, time_unit="h")) == "UNIT_DIFF"
    assert compare_ast(rule(time_min=7, time_max=14), rule(time_min=1, time_max=2, time_unit="w")) == "EQ"
    assert compare_ast(rule(time_min=1, time_max=3), rule(time_min=2, time_max=4)) == "COND_DIFF"


@pytest.mark.parametrize("start,end", [
    ("2016-06-03T10:00+02:00", "2016-06-06T09:00+02:00"),
    ("2016-10-29T12:00+02:00", "2016-10-30T12:00+01:00"),
])
def test_cap_engine_distinguishes_elapsed_hours(start, end):
    engine = Declare4Py(timezone="Europe/Berlin", calendar_periods=True)
    events = [{"concept:name": name, "_ts_sec": pd.Timestamp(ts).timestamp()}
              for name, ts in [("A", start), ("B", end)]]
    day, hours = engine.parse_decl_lines([decl_line(rule(time_max=1)), decl_line(rule(time_max=24, time_unit="h"))])
    assert engine._check_single_trace(events, day, True).state == "Satisfied"
    assert engine._check_single_trace(events, hours, True).state == "Violated"


@pytest.mark.parametrize("attr,expected", [("date", "REVERSED"), ("case:year", "EQ")])
def test_swapped_exclusion(attr, expected):
    a = rule("Not Co-Existence", activation_attr=attr, activation_op="==", activation_val="2016")
    assert compare_ast(a, {**a, "activation_activity": "B", "target_activity": "A"}) == expected


def test_rounded_agreement_cannot_win_over_exact_match():
    pred = ["Satisfied"] * 43809
    states = {"pred": pred, "different": ["Violated", *pred[1:]], "same": pred}
    assert best_gold_match(["different", "same"], "pred", states)["gold_line"] == "same"


def test_scoped_conformance_and_stale_scores():
    with pytest.raises(ValueError):
        _scoped({"p": ["Satisfied"]}, None, [2016])
    assert _scoped({"p": ["Satisfied", "Violated"]}, [2015, 2016], [2016]) == {"p": ["Violated"]}
    clause = {"years": [2016], "gold": [{"cases": 1}], "pred": {"Y": {"tp": 0, "fp": 0, "fn": 0, "tn": 1}}}
    conf = {"cases": 3, "clauses": {"DE-1": clause}}
    assert check_conformance(conf) == []
    clause["pred"]["Y"]["tn"] = 3
    assert check_conformance(conf)
    stale = check_scores({"configs": {}}, {"X": {"a": {"outcome": "BASELESS"}}, "Y": {}}, {"a": {"kind": "trap"}})
    assert any("đã đủ" in msg for msg in stale)
    assert any("thiếu 1" in msg for msg in stale)


def test_snapshot_and_metadata_change(tmp_path):
    gold_path = tmp_path / "gold.json"
    gold_path.write_text(json.dumps({"status": "approved", "clauses": {"a": {}}}))
    doc = {"config": "X", "predictions": {"a": {"outcome": "FAILED"}}, "summary": {"FAILED": 1}}
    source = tmp_path / "predictions_X.json"
    source.write_text(json.dumps(doc))
    (tmp_path / "predictions_Y.json").write_text(json.dumps({"config": "Y", "predictions": {}}))
    dest = tmp_path / "audit"
    manifest = snapshot(tmp_path, dest, gold_path)
    assert set(manifest["included"]) == {"X"}
    assert manifest["incomplete"]["Y"]["rows"] == 0
    assert not (dest / "predictions_Y.json").exists()
    (dest / "scores.json").write_text(json.dumps({"configs": {"X": {}}, "prediction_sha256": manifest["included"]}))
    assert not check_outputs(dest, None, {}, {"a": {}}, {})["violations"]
    (dest / source.name).write_text(json.dumps({**doc, "model": "changed"}))
    assert check_outputs(dest, None, {}, {"a": {}}, {})["violations"]


def test_full_batch_byte_limit():
    records = [dict(node_id=str(i), has_numeric_bound=False, doc_id="R", article_title="đ", text="ở"*30, round=1)
               for i in range(15)]
    limit = len(render_batch(records[:2], 1, 10).encode()) - 1
    batches = make_batches(records, 15, limit)
    assert all(len(batch) == 1 or len(render_batch(batch, i, len(batches)).encode()) <= limit
               for i, batch in enumerate(batches, 1))
    assert [r for batch in batches for r in batch] == records


@pytest.mark.parametrize("tpl,timed", [
    ("Response", True), ("Not Response", True), ("Precedence", True), ("Not Precedence", True),
    ("Response", False), ("Chain Response", False), ("Chain Precedence", False),
    ("Alternate Precedence", False), ("Alternate Response", False), ("Not Co-Existence", False),
    ("Init", False), ("Choice", False),
])
def test_bounds_match_engine_on_every_order(tpl, timed):
    engine = Declare4Py(calendar_periods=True, timezone="Europe/Berlin")
    ast = rule(tpl, activation_attr="success", activation_op="==", activation_val=True)
    if tpl == "Init":
        ast["target_activity"] = None
    if timed:
        ast.update(time_unit="d", time_max=1)
    spec, = engine.parse_decl_lines([decl_line(ast)])
    rows = [{"concept:name": name, "success": ok, "_ts_sec": 100, "case:concept:name": "c", "case:year": "2016"}
            for name, ok in [("A", True), ("B", True), ("C", True), ("A", False)]]
    bounds, observed = rule_bounds(pd.DataFrame(rows), ["c"], ast, engine, spec)
    def bad(events):
        return engine._check_single_trace(events, spec, True).state == "Violated"
    possible = {bad(p) for p in permutations(rows)}
    expected = "order_dependent" if len(possible) == 2 else ("always_violated" if True in possible else "always_satisfied")
    assert bounds[expected] == sum(bounds.values()) == 1
    assert ("c" in observed) == bad(rows)
