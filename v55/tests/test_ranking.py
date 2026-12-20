"""Synthetic masks and blind ranking checks. No release data is read here."""

import json
from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest

from v5.graph import ACCEPT, ACT, CANCEL, CASE, CREATE, DEV_SHA, LIFE, TIME, Graph
from v55 import ranking as r


def event(case, token, activity, day, owner=None):
    return {
        CASE: case,
        "EventID": case + token,
        ACT: activity,
        TIME: f"2020-01-{day:02}T00:00:00Z",
        LIFE: "complete",
        "OfferID": case + owner if owner else None,
    }


def rows(case, day=6, owner="new"):
    return [
        event(case, "old", CREATE, 1),
        event(case, "new", CREATE, 2),
        event(case, "q", ACCEPT, day, owner),
    ]


def test_prefix_excludes_later_and_simultaneous_events():
    original = rows("z", owner=None)
    for day in (6, 7):
        g = Graph.build(original + [event("z", "later", CANCEL, day, "new")], DEV_SHA)
        q = g.one("zq")
        assert r._candidates(r.prefix(g, q), q)[0] == ["znew", "zold"]
        assert r._candidates(g, q)[0] == ["zold"]
    g = Graph.build(rows("z"), DEV_SHA)
    with pytest.raises(ValueError, match="masked"):
        r._candidates(g, g.one("zq"))


def test_only_target_changes_when_hidden_owner_changes():
    views = []
    for owner in ("old", "new"):
        records = rows("a", owner=owner)
        records[-1].update(Accepted=owner == "old", Selected=owner == "new")
        data, _ = r._samples([Graph.build(records, DEV_SHA)])
        views.append(data["prefix"][0])
    x, y = views
    assert x.x == y.x
    assert (x.target, y.target) == (1, 0)


def test_alias_grouping_and_no_training_on_held_variants():
    graphs = [Graph.build(rows(str(i), 6 + i // 2), DEV_SHA) for i in range(8)]
    aliases, folds = r._split(graphs)
    assert len(set(aliases.values())) == 4
    assert folds["0"] == folds["1"]
    assert r._split(graphs[::-1]) == (aliases, folds)
    samples = r._samples(graphs)[0]["prefix"]
    held = [j for j, q in enumerate(samples) if folds[q.case] == folds["0"]]
    baseline, _ = r._oof(samples, folds)
    changed = [replace(q, target=-1) if j in held else q for j, q in enumerate(samples)]
    after, _ = r._oof(changed, folds)
    # Labels legitimately change measured recovery. Scheduling scores must not.
    np.testing.assert_array_equal(baseline[held, :, 3], after[held, :, 3])
    for name in r.LEARNED:
        assert np.all(baseline[held, r.METHODS.index(name), 0] == 1)


def test_history_ablation_and_symbolic_predecessor():
    records = rows("b", owner=None)
    records.append(event("b", "ret", "O_Returned", 4, "old"))
    g = Graph.build(records, DEV_SHA)
    _, x = r._candidates(g, g.one("bq"))
    scores = r._scores(x, {})
    assert scores["recent"].argmax() == 0
    assert scores["symbolic"].argmax() == 1
    baseline = Graph.build(rows("b", owner=None), DEV_SHA)
    _, plain = r._candidates(baseline, baseline.one("bq"))
    train = [r.Query("c", "single", x, 1)]
    for name in ("logistic_time", "mlp_time"):
        model = r._fit(train, name, 5501)
        np.testing.assert_array_equal(model(x), model(plain))


def test_ties_missed_candidates_and_cost_cap():
    scores = np.array([2, 2, 1])
    assert r._outcome(scores, 0, "uniform")[:3] == (0.5, 1.0, 1.5)
    assert r._outcome(scores, -1, "recent")[:3] == (0, 0, 2)
    assert r._outcome(np.array([3]), 0, "mlp")[:3] == (1, 1, 1)
    empty = r.Query("a", "single", (), -1)
    scores, details = r._oof([empty], {"a": 0, "b": 1})
    assert all(f["uniform_fallback"] for f in details)
    summary = r._summary([empty], scores, {"a": "x"})
    assert summary["truth_unavailable"] == summary["zero"] == 1
    assert summary["methods"]["mlp"]["probes_per_top2_hit"] is None


def test_verified_cohort_reproducible_budget_and_read_only(monkeypatch):
    logs = {str(i): rows(str(i), 6 + i) for i in range(6)}
    before = deepcopy(logs)
    monkeypatch.setattr(
        r.release, "load", lambda s, c: (before, {"source": DEV_SHA, "split": "dev"})
    )
    result = r.evaluate(logs)
    assert logs == before
    assert result == r.evaluate({k: v[::-1] for k, v in logs.items()})
    json.dumps(result, allow_nan=False)
    for horizon in result["horizons"].values():
        summary = horizon["ambiguous"]
        assert summary["cases"] == 6
        assert summary["queries"] == horizon["all"]["queries"]
        assert summary["budget"]["100"]["slots"] == summary["queries"]
        for name, method in summary["methods"].items():
            assert method["top1"] == summary["budget"]["100"]["methods"][name]["hits"]
            assert method["probes"] == 2 * summary["queries"] - method["top1"]
    logs["0"][-1]["OfferID"] = "different"
    with pytest.raises(ValueError, match="verified dev"):
        r.evaluate(logs)


def test_non_dev_rejected_before_loading(monkeypatch):
    monkeypatch.setattr(r.release, "load", lambda *a: pytest.fail("Unexpected read"))
    with pytest.raises(ValueError, match="Dev only"):
        r.evaluate({}, split="heldout")
