import numpy as np
import pytest

from v82 import benchmark as base
from v83 import benchmark as bm


def test_no_events_abstains_without_dropping_positive():
    p = bm._prediction([], None, lambda: pytest.fail("called upstream"))
    y = np.ones((1, len(bm.CODES)), dtype=np.int8)
    measures = base._summary(y, p[None, :, :])["methods"]
    assert measures["decision"]["decisions"] == 0
    assert all(
        not row["tp"] and not row["fp"] and row["fn"] == 22 for row in measures.values()
    )


def test_no_eligible_cases_retains_nulls():
    groups = {name: {} for name in ("clean", *bm.COMMON, *bm.EXTENDED)}
    out = bm._score({}, groups, {"reversed": {}}, {})
    for row in [
        out["clean"],
        out["common"],
        out["extended"],
        *out["leave_one_out"].values(),
        *out["families"].values(),
        *out["sensitivity"].values(),
        out["probes"]["reversed"],
    ]:
        assert row["pairs"] == 0 and row["methods"]["screen"]["f1"] is None
    assert all(
        g["applications"] == 0
        and all(
            d["ci95"] is None and d["delta"] is None for d in g["delta_f1"].values()
        )
        for g in out["bootstrap"].values()
    )


def test_only_one_family_missing_does_not_change_other_counts():
    p = bm._prediction([], None, None)
    truth = {"id": [1] * 22}
    groups = {k: {"id": "view"} for k in ("clean", *bm.COMMON, *bm.EXTENDED)}
    groups["F18"] = {}
    out = bm._score({"view": p}, groups, {}, truth)
    assert out["families"]["F18"]["applications"] == 0
    assert out["common"]["case_visits"] == 9
    assert out["extended"]["case_visits"] == 5


def test_nonempty_reuses_frozen_predictions(monkeypatch):
    rows = [{"EventID": "A"}]
    test = object()
    monkeypatch.setattr(
        base, "_infer", lambda r, s: test if (r, s) == (rows, {}) else None
    )
    assert bm._prediction(rows, {}, None) is test
