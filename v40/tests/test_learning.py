"""No official traces. The gradient test exercises all message-passing layers."""

from dataclasses import replace

import numpy as np
import pytest

from src.loan_v3.common import encode
from v38 import model as m
from v39.tests.test_learning import event, renamed, trace
from v40 import learning as l


def sample(i=0):
    rows = trace(9 + i)
    return (*rows[:3], event(7, m.CANCEL, "a", 6), *rows[3:])


def test_soft_symbolic_term_and_neighbour_gradient():
    rows = sample()
    g = l._graph(rows, replace(rows[-2], offer=None))
    assert g.docs == ["b", "a"]
    assert g.terminal == [False, True]
    b = l._batch([(g, 1), (g, 0)])
    params = l._initialize()
    loss0, _ = l._objective(b, params, 0)
    loss1, gradients = l._objective(b, params, l.PENALTY)
    assert loss1 > loss0
    for p, d in zip(params, gradients, strict=True):
        ix = np.unravel_index(np.abs(d).argmax(), p.shape)
        assert d[ix] != 0
        step = 1e-6
        prior = p[ix]
        p[ix] = prior + step
        right = l._objective(b, params, l.PENALTY)[0]
        p[ix] = prior - step
        left = l._objective(b, params, l.PENALTY)[0]
        p[ix] = prior
        assert d[ix] == pytest.approx((right - left) / (2 * step), abs=1e-6)


def test_graph_and_scores_independent_of_future_flags_and_alias():
    rows = sample()
    q = replace(rows[-2], offer=None)
    visible = (*rows[:-2], q)
    future = (rows[-1], event(8, m.CREATE, "a", 34), replace(rows[0], time=q.time))
    baseline = l._graph(visible, q)
    assert baseline == l._graph(visible + future, q)
    assert baseline == l._graph([replace(e, terms=400, score=120) for e in visible], q)
    alias = renamed(visible)
    g = l._graph(alias, next(e for e in alias if e.act == m.ACCEPT))
    assert replace(g, docs=baseline.docs) == baseline
    # A conflicting copy disqualifies only its own document.
    assert l._graph((*visible, replace(rows[4], time=0)), q).docs == ["a"]
    assert len(l._graph((rows[0], q), q).docs) == 1
    tied = replace(rows[4], time=0)
    assert not l._graph((rows[0], tied, q), q).docs


def test_model_report_and_oof_alias_guard():
    dev = {str(i): sample(i) for i in range(19)}
    dev["alias"] = renamed(dev["0"])
    models = l.models_for(dev, dev, True)
    assert models["0"] is models["alias"]
    with pytest.raises(ValueError):
        l.models_for(dev, {"test": renamed(dev["1"])}, False)
    with pytest.raises(ValueError):
        l.models_for(dev, {"0": sample(55)}, False)
    with pytest.raises(ValueError):
        l.models_for(dev, {"other": sample(88)}, True)
    a = l.evaluate(dev, dev, True)
    assert encode(a) == encode(l.evaluate(dict(reversed(list(dev.items()))), dev, True))
    assert sum(f["evaluation_applications"] for f in a["models"]) == len(dev)
    for f in a["models"]:
        assert f["training_applications"] + f["calibration_applications"] + f[
            "evaluation_applications"
        ] == len(dev)
    assert set(a["by_seed"]) == {"381", "382", "383"}
    for scope in ("all", "multi"):
        for method in l.METHODS:
            s = a[scope][method]
            assert 0 <= s["first"] <= s["recovered"] <= s["requests"]
            assert 0 <= s["accepted"] <= s["requests"]
            assert s["risk"] is None or 0 <= s["risk"] <= 1
            assert 0 <= s["brier"] <= 1
            assert 0 <= s["ece"] <= 1
    assert a["beyond_budget"]["gnn"]["requests"] == 0
    assert a["beyond_budget"]["gnn"]["coverage"] is None
    assert (
        a["single"]["gnn"]["requests"] + a["multi"]["gnn"]["requests"]
        == a["all"]["gnn"]["requests"]
    )
    assert a["single"]["gnn"]["raw_brier"] == 0


def test_grouped_calibration_and_rejection():
    rows = sample()
    dev = {"only": rows}
    model = l.models_for(dev, {"other": sample(12)}, False)["other"]
    view = (*rows[:-2], replace(rows[-2], offer=None))
    assert l.rank(view, model) == {5: []}
    with pytest.raises(ValueError):
        l.rank((*view, view[-1]), model)
    assert not l.rank(rows, model)
    held = l.evaluate(dev, {"other": sample(12)}, False)
    assert held["multi"]["gnn_symbolic"]["risk"] is None
    assert held["all"]["linear"]["accepted"] == 0


def test_calibration_requires_groups_and_reports_manual_lookup():
    logits = np.array([2.0, 0.0])
    records = [("alias", logits, 0)] * 30
    assert l._calibrate(records)["threshold"] is None
    cal = l._calibrate([(str(i), logits, 0) for i in range(3)])
    assert cal["threshold"] == 0.5
    assert l._predict(logits, cal)[1]
    assert not l._predict(np.zeros(3), cal)[1]
    assert not l._predict(np.array([]), cal)[1]
    rows = sample()
    model = l._fit({"x": sample(7)}, {})
    # Supply a known passing calibration to exercise the positive branch.
    model = replace(model, calibration={"gnn_symbolic": cal})
    q = replace(rows[-2], offer=None)
    prefix = (*rows[:-2], q)
    original = l.rank(prefix, model)
    assert set(original[5]) == {"a", "b"}
    assert l.rank((*prefix, event(11, m.CREATE, "b", 99)), model) == original
    assert l.rank((q,), model) == {5: []}
    alias = l.rank(renamed(prefix), model)
    assert alias[195] == [{"a": "z", "b": "a"}[k] for k in original[5]]


def test_disjoint_message_paths_and_no_event_edges():
    rows = sample()
    q = replace(rows[-2], offer=None)
    g = l._graph(rows, q)
    empty = l._graph((rows[0], rows[4]), q)
    params = l._initialize()
    logits = l._forward(l._batch([(g, 0), (empty, 0)]), params)[0]
    assert not empty.edges
    np.testing.assert_allclose(logits[:2], l._forward(l._batch([(g, 0)]), params)[0])
    np.testing.assert_allclose(
        logits[2:], l._forward(l._batch([(empty, 0)]), params)[0]
    )
    assert not np.allclose(logits[:2], logits[2:])
