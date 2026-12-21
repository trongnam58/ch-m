"""Private data and model weights are not needed by these regression tests."""

import json
from hashlib import sha256

import numpy as np
import pytest

from v82 import benchmark as bm


def _controls():
    return {m: dict.fromkeys(bm.CODES, bm.YES) for m in bm.BASE}


def _record():
    return {
        "decisions": dict.fromkeys(bm.CODES, bm.UNK),
        "details": {k: {"reasons": []} for k in bm.CODES},
        "pending": {k: {"trace_flag": False} for k in bm.CODES},
        "legal_verdict": None,
    }


def test_inference_separates_technical_verdict_from_screening(monkeypatch):
    data, controls = _record(), _controls()
    controls["kg_trace"].update(
        R01=bm.NO, R02="CONFLICT", R04=bm.UNK, R12=bm.NO, R15=bm.NO
    )
    controls["sql_object"].update(R02=bm.NO, R04=bm.NO)
    data["pending"]["R01"]["trace_flag"] = True
    data["decisions"]["R21"] = bm.NO
    data["pending"].pop("R21")
    monkeypatch.setattr(bm.policy, "assess", lambda rows: data)
    predictions = bm._infer([{}], controls)
    by_arm = {
        arm: {k for k, v in zip(bm.CODES, values, strict=True) if v == 1}
        for arm, values in zip(bm.ARMS, predictions, strict=True)
    }
    assert by_arm["hybrid"] == {"R01", "R02", "R12", "R15"}
    assert by_arm["flag"] == {"R01", "R21"}
    assert by_arm["screen"] == {"R01", "R12", "R15", "R21"}
    assert by_arm["decision"] == {"R21"}


def test_inference_rejects_scorer_metadata_and_partial_controls():
    p = _controls()
    with pytest.raises(ValueError, match="inputs"):
        bm._infer([{"_position": 12}], p)
    with pytest.raises(ValueError, match="inputs"):
        bm._infer([{}], p | {"reference": {}})
    with pytest.raises(ValueError, match="inputs"):
        bm._infer([{}], p | {"scenario": "F6"})
    p["github"].pop("R22")
    with pytest.raises(ValueError, match="rule"):
        bm._infer([{}], p)


def test_detect_drift_even_when_case_counts_and_labels_match():
    selectors = {"F6": {"case1": "view1", "case2": "view2"}}
    changed = {"case2": ("view1", []), "case1": ("view2", [])}
    with pytest.raises(ValueError, match="view"):
        bm._selected("F6", changed, selectors)


def test_ledger_changes_between_manifest_and_inference(tmp_path, monkeypatch):
    (tmp_path / "ledger.jsonl").write_bytes(b"changed")
    metadata = {"files": {"ledger.jsonl": sha256(b"old").hexdigest()}}
    monkeypatch.setattr(bm, "manifest", lambda *args: ("digest", metadata))
    with pytest.raises(ValueError, match="changed"):
        bm._ledger(tmp_path)


def test_ledger_changes_before_scoring(tmp_path, monkeypatch):
    logs = {f"case{i}": [] for i in range(125)}
    selectors = {"clean": {bm.common.key(k): k for k in logs}}
    monkeypatch.setattr(
        bm,
        "_ledger",
        lambda folder: ("digest", sha256(b"old").hexdigest(), {}, selectors),
    )

    def predict(*args):
        (tmp_path / "ledger.jsonl").write_bytes(b"changed")
        return {}, {}, {}, 0

    monkeypatch.setattr(bm, "_predict", predict)
    with pytest.raises(ValueError, match="changed during inference"):
        bm.run(logs, tmp_path)


def test_partial_cohort_and_truncated_grid_rejected(monkeypatch):
    monkeypatch.setattr(bm, "_ledger", lambda folder: ("digest", "", {}, {"clean": {}}))
    with pytest.raises(ValueError, match="pinned dev cohort"):
        bm.run({}, None)
    with pytest.raises(ValueError, match="baseline"):
        bm._predict({}, {}, {"clean": {}})


def test_twins_preserve_object_and_do_not_assume_a_truth_label():
    row = {
        "EventID": "e1",
        "OfferID": "o1",
        "concept:name": "O_Created",
        "lifecycle:transition": "complete",
        "time:timestamp": "2016-04-12T16:25:00Z",
        "_position": 4,
    }
    variants = dict(bm._twins([row], 0))
    assert variants["paired"] == variants["reversed"]
    assert [e["lifecycle:transition"] for e in variants["paired"]] == [
        "complete",
        "suspend",
    ]
    assert len(variants["replacement"]) == 1
    assert variants["replacement"][0]["lifecycle:transition"] == "suspend"
    assert len({r["EventID"] for r in variants["different_id"]}) == 2
    assert row["_position"] == 4 and row["lifecycle:transition"] == "complete"
    assert all(
        "_position" not in r and r["OfferID"] == "o1"
        for records in variants.values()
        for r in records
    )


def test_abstention_and_unknown_reference_are_not_correct_claims():
    y = np.asarray([[1, 1, -1, -1, 0, 0]])
    p = np.asarray([[[1, -1, 1, 0, 1, -1]] * len(bm.ARMS)])
    table = bm._summary(y, p)
    assert (table["pairs"], table["determinate"], table["unscored"]) == (6, 4, 2)
    auto = table["methods"]["decision"]
    assert (auto["tp"], auto["fp"], auto["fn"]) == (1, 1, 1)
    assert auto["coverage"] == 0.75
    assert auto["false_compliance"] == 1
    assert auto["unscored_claims"] == 2 and auto["unscored_flags"] == 1
    assert auto["selective_error"] == 2 / 3
    assert auto["f1"] == 0.5
    assert "coverage" not in table["methods"]["screen"]


def test_no_support_does_not_default_to_success():
    y = np.zeros((1, 2))
    pred = np.zeros((1, len(bm.ARMS), 2))
    table = bm._summary(y, pred)
    auto = table["methods"]["decision"]
    assert all(auto[k] is None for k in ("f1", "recall", "precision", "coverage"))
    result = bm._bootstrap(y, pred, ["case"])
    assert result["delta_f1"]["screen_minus_flag"] == {
        "valid_draws": 0,
        "delta": None,
        "ci95": None,
    }
    json.dumps(result, allow_nan=False)


def test_bootstrap_pairs_by_application_and_keeps_repeated_views():
    y = np.asarray([[1, -1], [1, 1]])
    p = np.zeros((2, len(bm.ARMS), 2))
    p[0, bm.ARMS.index("screen"), 0] = 1
    few = bm._bootstrap(y, p, ["c1", "c2"])
    many = bm._bootstrap(np.tile(y, (5, 1)), np.tile(p, (5, 1, 1)), ["c1", "c2"] * 5)
    assert few == many
    assert few["applications"] == 2
    assert few["delta_f1"]["screen_minus_flag"]["delta"] == 0.5


def test_family_and_semantics_ablations_do_not_pool_probes():
    p = np.zeros((len(bm.ARMS), len(bm.CODES)), dtype=np.int8)
    q = p.copy()
    q[bm.ARMS.index("screen"), bm.CODES.index("R12")] = 1
    groups = {k: {"cid": "original"} for k in ("clean", *bm.COMMON, *bm.EXTENDED)}
    groups["F6"] = {"cid": "altered"}
    truth = {"cid": [1] * len(bm.CODES)}
    results = bm._score(
        {"original": p, "altered": q}, groups, {"twins": {"cid": "altered"}}, truth
    )
    assert results["common"]["methods"]["screen"]["tp"] == 1
    assert results["common"]["applications"] == 1
    assert results["screen_vs_kg_disagreements"] == 1
    assert results["screen_vs_flag"]["distinct_application_rules"] == 1
    assert results["leave_one_out"]["F6"]["methods"]["screen"]["tp"] == 0
    assert results["sensitivity"]["without_R12"]["methods"]["screen"]["tp"] == 0
    assert results["extended"]["methods"]["screen"]["tp"] == 0
    assert results["probes"]["twins"]["methods"]["screen"]["tp"] == 1
    json.dumps(results, allow_nan=False)
