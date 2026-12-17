"""Temporal link retrieval must not infer identity from hidden or later evidence."""

from dataclasses import replace

import pytest

from src.loan_v3 import common
from v38 import model as m
from v39 import learning as l


def event(i, activity, offer, t):
    return m.Event(
        i,
        activity,
        t * 10**9,
        offer if activity == m.CREATE else f"e{i}",
        None if activity == m.CREATE else offer,
        "complete",
        None,
        None,
    )


def trace(gap=7):
    return (
        event(0, m.CREATE, "a", 0),
        event(1, m.CREATED, "a", 1),
        event(2, m.SENT, "a", 3),
        event(3, m.CREATE, "b", gap),
        event(4, m.CREATED, "b", gap + 1),
        event(5, m.ACCEPT, "a", gap + 4),
        event(6, m.CANCEL, "b", gap + 7),
    )


def renamed(rows):
    return tuple(
        replace(
            e,
            pos=200 - e.pos,
            time=e.time + 9 * m.DAY,
            eid="z" if e.eid == "a" else "a" if e.eid == "b" else "x" + e.eid,
            offer="z" if e.offer == "a" else "a" if e.offer == "b" else None,
            terms=999,
            score=456,
        )
        for e in reversed(rows)
    )


def test_prefix_only_and_alias_invariance():
    model = l.fit({"train": trace(11)})
    rows = trace()
    q = replace(rows[5], offer=None)
    visible = (*rows[:5], q)
    base = l.rank(visible, model)
    assert set(base[5]) == {"a", "b"}
    # A future conflict on a source and a tie must never influence the ranking.
    later = event(7, m.CREATE, "b", 100)
    tie = replace(event(8, m.CREATE, "a", 99), time=q.time)
    assert l.rank((*visible, rows[-1], later, tie), model) == base
    aliases = l.rank(renamed(visible), model)
    assert aliases[195] == [{"a": "z", "b": "a"}[k] for k in base[5]]
    assert l.group_key(visible) == l.group_key(renamed(visible))
    assert l.rank(rows, model) == {}


def test_only_prior_distinct_documents():
    model = l.fit({})
    rows = trace()
    q = replace(rows[5], offer=None)
    assert l.rank((q,), model) == {q.pos: []}
    assert l.rank((rows[0], q), model) == {q.pos: ["a"]}
    assert l.rank((rows[0], rows[3], q), model) == {q.pos: ["b", "a"]}
    assert l.rank((rows[0], replace(rows[3], time=0), q), model) == {q.pos: []}
    assert l.rank((rows[0], replace(rows[0], pos=11, time=1), q), model) == {q.pos: []}
    assert l.rank((rows[0], replace(rows[0], pos=11), q), model) == {q.pos: ["a"]}
    assert l.rank((rows[0], replace(q, time=None)), model) == {q.pos: []}


def test_alias_fold_exclusion_and_disjoint_data():
    dev = {"x": trace(), "alias": renamed(trace()), "other": trace(55)}
    models = l.models_for(dev, dev, True)
    assert models["x"] is models["alias"]
    assert models["x"].applications <= 1
    with pytest.raises(ValueError):
        l.models_for(dev, {"y": renamed(trace())}, False)
    with pytest.raises(ValueError):
        l.models_for(dev, {"x": trace(34)}, False)
    with pytest.raises(ValueError):
        l.models_for(dev, {"a": trace(34)}, True)
    assert l.models_for(dev, {"y": trace(77)}, False)["y"].applications == 3


def test_scores_and_replay():
    dev = {f"case{i}": trace(6 + i) for i in range(14)}
    a = l.evaluate(dev, dev, True)
    b = l.evaluate(dict(reversed(list(dev.items()))), dev, True)
    assert common.encode(a) == common.encode(b)
    assert set(a["by_seed"]) == {"381", "382", "383"}
    assert sum(s["evaluation_applications"] for s in a["models"]) == 14
    assert all(s["training_applications"] < 14 for s in a["models"])
    assert set(a["all"]) == {"chronology", "heuristic", "linear", "neural"}
    for name, stats in a["all"].items():
        assert stats["requests"] == 42
        assert stats["recall_at_2"] == 1
        assert stats["opened"] == 2 * stats["requests"] - stats["first"]
        assert 0 < a["multi"][name]["requests"] < 42
        assert a["multi"][name]["recall_at_1"] <= 1
    assert a["multi"]["chronology"]["first"] < a["multi"]["chronology"]["requests"]
    assert a["all"]["neural"]["first"] > a["all"]["chronology"]["first"]


def test_single_candidate_no_fake_accuracy():
    logs = {"a": trace()[:3], "b": trace()[:3]}
    result = l.evaluate(logs, logs, True)
    assert result["multi"]["neural"]["requests"] == 0
    assert result["multi"]["neural"]["recall_at_2"] is None
    assert result["all"]["neural"]["recall_at_1"] == 1
    assert all(item["fallback"] for item in result["models"])


def test_ranking_options_and_invalid_inputs():
    rows = trace()
    q = replace(rows[5], offer=None)
    events = (*rows[:5], q)
    assert l.rank(events, None, "chronology")[5] == ["b", "a"]
    assert l.rank(events, None, "heuristic")[5] == ["a", "b"]
    with pytest.raises(ValueError):
        l.rank(events, None, "neural")
    with pytest.raises(ValueError):
        l.rank((*events, q), None, "chronology")
    with pytest.raises(ValueError):
        l.evaluate({}, {}, True)


def test_new_split_and_budget_limited_population():
    train = {"dev": trace()}
    evaluation = {}
    for i in range(14):
        rows = trace(i + 100)
        evaluation[f"test{i}"] = (*rows, event(7, m.CREATE, "c", 5))
    result = l.evaluate(train, evaluation, False)
    assert result["settings"]["training"] == "dev_only"
    assert result["models"][0]["training_applications"] == 1
    assert (
        0
        < result["beyond_budget"]["linear"]["requests"]
        < result["all"]["linear"]["requests"]
    )
    assert result["beyond_budget"]["chronology"]["recall_at_2"] < 1


def test_training_data_cannot_leak_query_fields():
    rows = trace()
    q = rows[5]
    first = l._features(rows, q)
    changed = tuple(replace(e, terms=95, score=9) for e in rows)
    # Neither the hidden target nor an outcome field may be used for scoring.
    assert l._features(changed, replace(q, offer="b")) == first
    assert l._features(rows[:5], replace(q, offer=None)) == first
    assert l._features((*rows, event(9, m.ACCEPT, "b", 9)), q) == first
