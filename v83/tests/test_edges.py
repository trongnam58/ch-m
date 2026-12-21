"""Synthetic-only invariants and differential tests for offer suggestions."""

import json
from copy import deepcopy

import pytest

from v5.graph import CREATE, CREATED, SENT, Graph
from v80.links import experiment
from v82.samples import row
from v83 import edges


def _example():
    return [
        row("A", CREATE, 1),
        row("B", CREATE, 2),
        row("h", CREATED, 3, "B"),
        row("q", SENT, 4, "B"),
        row("future", "O_Accepted", 6, "A"),
    ]


def test_suggestion_uses_only_a_strict_prefix_and_never_writes():
    rows = [row("A", CREATE, 1), row("q", SENT, 3)]
    before = deepcopy(rows)
    result = edges.suggest(rows, "q")
    assert rows == before
    assert result["issued_by"] == "symbolic"
    assert result["proposed_offer"] == "A"
    assert result["updates"] == 0
    assert result["requires_independent_verification"] is True
    assert result["legal_verdict"] is None
    for minute in (3, 4, None):
        context = row("extra", CREATED, minute or 0, "B")
        if minute is None:
            context["time:timestamp"] = None
        assert edges.suggest([context, *reversed(rows)], "q") == result


@pytest.mark.parametrize(
    "act", ["O_Cancelled", "O_Refused", "O_Accepted", SENT, "O_Returned"]
)
def test_unrelated_orphan_does_not_block_when_stage_or_terminal_excludes_it(act):
    rows = [row("A", CREATE, 1), row("other", act, 2, "B"), row("q", SENT, 3)]
    choice = edges.suggest(rows, "q")
    assert choice["any_orphan"] is True
    assert choice["proposed_offer"] == "A"
    # An incomplete terminal/phase label cannot safely exclude this offer.
    rows[1]["lifecycle:transition"] = "start"
    assert edges.suggest(rows, "q")["reason"] == "possible_orphan"


@pytest.mark.parametrize(
    "origin",
    [
        [],
        [row("B", CREATE, 0, "wrong")],
        [row("B", CREATE, 0, **{"lifecycle:transition": "start"})],
    ],
)
def test_missing_or_invalid_creation_defers_singleton(origin):
    rows = [*origin, row("A", CREATE, 1), row("h", CREATED, 2, "B"), row("q", SENT, 3)]
    choice = edges.suggest(rows, "q")
    assert choice["feasible"] == 1
    assert choice["proposed_offer"] is None
    assert choice["issued_by"] == "none"
    assert choice["reason"] == "possible_orphan"


def test_indistinguishable_first_event_can_still_give_wrong_singleton():
    logs = {
        "SYNTHETIC": [
            row("A", CREATE, 1),
            row("B", CREATE, 2),
            row("q", CREATED, 3, "B"),
        ]
    }
    result = edges.study(logs, unseen=True)
    missing = result["groups"]["missing_origin"]
    assert missing["possible_orphan"] == 0
    assert missing["issued"]["possible_orphan"]["symbolic"]["wrong"] == 1
    assert missing["arms"]["possible_orphan"]["error_given_return"] == 1


@pytest.mark.parametrize(
    "extra",
    [
        [row("q", SENT, 2, "A")],
        [row("q", "A_Validating", 2)],
        [row("q", SENT, 2), row("q", SENT, 3)],
        [row("q", SENT, 2, **{"time:timestamp": None})],
        [row("q", SENT, 2, **{"lifecycle:transition": "schedule"})],
        [],
    ],
)
def test_reject_an_existing_link_or_unusable_query(extra):
    with pytest.raises(ValueError):
        edges.suggest([row("A", CREATE, 1), *extra], "q")


def test_reject_non_prefix_and_unmasked_inputs():
    graph = Graph.build(_example(), edges._SOURCE)
    with pytest.raises(ValueError, match="unlinked"):
        edges._risks(graph, graph.one("q"))
    rows = _example()
    rows[3]["OfferID"] = None
    graph = Graph.build(rows, edges._SOURCE)
    with pytest.raises(ValueError, match="prefix"):
        edges._risks(graph, graph.one("q"))


@pytest.mark.parametrize("extra", [[], [row("h", CREATED, 3, "A")]])
def test_fast_projection_agrees_with_raw_rebuild_even_after_identity_collapse(extra):
    graph = Graph.build(_example() + extra, edges._SOURCE)
    masked = edges._masked_graph(graph)
    assert (masked is None) == bool(extra)
    q = graph.one("q")
    prefix = edges._prefix(graph, q)
    for chosen in (set(), {1}, set(range(len(prefix)))):
        view, query = edges._project(prefix, q, chosen, masked)
        rebuilt, other = edges._view(prefix, q, chosen)
        assert view.revision == rebuilt.revision
        assert [(e.uid, e.pos, e.values) for e in view.events] == [
            (e.uid, e.pos, e.values) for e in rebuilt.events
        ]
        assert query.owner is None
        assert edges._choices(view, query) == edges._choices(rebuilt, other)


def test_target_blind_masks_and_predictions_are_invariant_to_hidden_answer():
    def observe(owner):
        rows = _example()
        rows[3]["OfferID"] = owner
        graph = Graph.build(rows, edges._SOURCE)
        q = graph.one("q")
        prefix = edges._prefix(graph, q)
        view, query = edges._project(prefix, q, set(), edges._masked_graph(graph))
        return (
            list(edges._masks(graph.case, prefix)),
            view.revision,
            edges._choices(view, query),
        )

    assert observe("A") == observe("B")


def test_nested_origin_owner_mixed_and_joint_masks(monkeypatch):
    graph = Graph.build(_example(), edges._SOURCE)
    prefix = edges._prefix(graph, graph.one("q"))
    monkeypatch.setattr(edges, "SEEDS", (401,))
    monkeypatch.setattr(
        edges, "_draw", lambda cid, eid, seed: {"A": 80, "B": 9, "h": 27}[eid]
    )
    masks = {
        (name, rate): mask for name, rate, mask in edges._masks(graph.case, prefix)
    }
    for name in ("origin", "owner", "mixed", "joint"):
        assert masks[name, 5] == set()
        for a, b in zip(edges.RATES[:-1], edges.RATES[1:], strict=True):
            assert masks[name, a] <= masks[name, b]
    assert masks["origin", 10] == masks["mixed", 10] == {1}
    assert masks["owner", 10] == set()
    assert masks["joint", 10] == masks["mixed", 30] == {1, 2}
    q = graph.one("q")
    scores = {}
    for mode in ("origin", "joint"):
        scores[mode] = edges._choices(*edges._view(prefix, q, masks[mode, 10]))[0]
    assert scores["origin"]["v82"] == "A"
    assert scores["origin"]["possible_orphan"] is None
    assert scores["joint"]["possible_orphan"] == "A"


def test_differential_with_v80_and_consistent_strata():
    logs = {"SYNTHETIC": _example()}
    baseline = experiment(logs)
    before = deepcopy(logs)
    result = edges.study(logs, unseen=True)
    assert logs == before
    assert result["updates"] == 0
    assert "SYNTHETIC" not in json.dumps(result, allow_nan=False)
    one = result["groups"]["one"]
    assert result["queries"] == one["queries"] == baseline["queries"]
    assert one["ambiguous"] == baseline["ambiguous"]
    assert one["mlp_minus_recent"] == baseline["gated_mlp_minus_gated_recent"]
    for name, old in (
        ("raw_recent", "recent"),
        ("raw_mlp", "mlp"),
        ("recent", "gated_recent"),
        ("mlp", "gated_mlp"),
    ):
        assert one["arms"][name]["correct"] == baseline["arms"][old]["hit"]
        assert one["arms"][name]["infeasible"] == baseline["arms"][old]["infeasible"]
    assert result["groups"]["missing_origin"]["issued"]["v82"]["symbolic"]["wrong"] >= 1
    for by_rate in result["sensitivity"].values():
        assert set(by_rate) == set(map(str, edges.RATES))
        for groups in by_rate.values():
            assert groups["all"]["queries"] == result["queries"] * len(edges.SEEDS)
            assert (
                groups["all"]["queries"]
                == groups["retained"]["queries"] + groups["absent"]["queries"]
            )
            for group in groups.values():
                n = group["queries"]
                assert (
                    n == group["no_candidate"] + group["singleton"] + group["ambiguous"]
                )
                for a in group["arms"].values():
                    assert n == a["correct"] + a["wrong"] + a["abstain"]
                new = group["arms"]["possible_orphan"]
                old = group["arms"]["v82"]
                if n:
                    assert (
                        group["avoided_wrong_per_query"]["difference"]
                        == (old["wrong"] - new["wrong"]) / n
                    )
                    assert (
                        group["deferred_correct_per_query"]["difference"]
                        == (old["correct"] - new["correct"]) / n
                    )
                else:
                    assert new["coverage"] is None
                    assert group["mlp_minus_recent"] is None


def test_cohort_identity_and_empty_query_group():
    with pytest.raises(ValueError, match="cohort"):
        edges.study({"SYNTHETIC": _example()})
    with pytest.raises(ValueError, match="cohort"):
        edges.study({"other": _example()}, unseen=True)
    empty = edges.study({"SYNTHETIC": [row("A", CREATE, 1)]}, unseen=True)
    assert empty["queries"] == 0
    assert empty["groups"]["one"]["arms"]["v82"]["error_given_return"] is None
