"""Permutation, namespace and witness regression contracts for the unified graph."""

from itertools import permutations

import pytest

from v5.graph import ACCEPT, CANCEL, CREATE, LIFE, PENDING, REFUSE, SENT, Graph, key
from v5.pipeline import run
from v5.symbolic import CONFLICT, NO, UNKNOWN, YES, evaluate

from .test_loop import case, event, fact, feedback, registry


def build(rows):
    return Graph.build(rows, key("source"))


def decision(owner="o1"):
    return [
        event(CREATE, owner, 1, CreditScore=0),
        event(ACCEPT, "a", 3, owner),
        event(PENDING, "p", 4),
    ]


@pytest.mark.parametrize("token", ["none", " NuLL  ", "<NA>", " NaN "])
def test_placeholder_is_never_an_owner(token):
    g = build(decision(token))
    assert g.one("a").owner is None
    assert evaluate(g)["R17"]["supported"] == UNKNOWN


@pytest.mark.parametrize("column", ["source", "version"])
@pytest.mark.parametrize("other", ["other", "none", None])
def test_namespace_cannot_be_shared_or_partly_omitted(column, other):
    rows = [row | {column: "source-a"} for row in decision()]
    rows[1][column] = other
    with pytest.raises(ValueError):
        build(rows)


def test_unsupported_second_acceptance_blocks_claim():
    g = build(decision() + [event(ACCEPT, "b", 2) | {LIFE: "???"}])
    assert evaluate(g)["R17"]["supported"] == UNKNOWN


def test_r06_stronger_contradiction_survives_permutation():
    refusals = [event(REFUSE, "r1", 2, "o1"), event(REFUSE, "r0", 2)]
    results = [
        evaluate(build(decision() + list(pair)))["R06"]
        for pair in permutations(refusals)
    ]
    assert results[0] == results[1]
    assert results[0]["status"] == CONFLICT


def test_terminal_conflict_already_in_graph_blocks_credit_evidence():
    out = evaluate(build(decision() + [event(SENT, "s", 5, "o1")]))
    assert out["R17"]["status"] == NO
    assert out["R17"]["supported"] in (CONFLICT, UNKNOWN)


def test_quarantine_is_scoped():
    extra = [
        event("A_Create Application", "z", 1, **{"case:RequestedAmount": 200}),
        event(CREATE, "o2", 1),
        event("O_Created", "cc", 2, "o2"),
        event(SENT, "ss", 3, "o2"),
    ]
    g = build(decision() + extra)
    out = evaluate(g, blocked={"o1"})
    assert out["R17"]["status"] == NO
    assert out["R17"]["observed"] == out["R17"]["supported"] == CONFLICT
    assert out["R20"]["supported"] == out["R05"]["observed"] == YES
    assert "conflict" in out["R17"]["anchors"][0]["requests"]


def test_field_scoped_sources_and_coverage():
    g = build(case())
    f = fact(g, "CreditScore", 300, "o1", "SCORE")
    result = run(g, rank=None, register=registry(g, f), feedback=[feedback(g, f)])
    anchors = {k: r["anchors"] for k, r in result["rules"].items()}
    assert {
        k
        for k, items in anchors.items()
        if any("SCORE" in a["documents"] for a in items)
    } == {"R17"}
    cited = anchors["R17"][0]["sources"]
    assert [(s["uid"], s["field"]) for s in cited] == [(g.one("o1").uid, "CreditScore")]
    assert set(anchors["R03"][0]["requests"]) == {"chronology", "log_coverage"}
    assert set(anchors["R06"][0]["requests"]) == {"refusal_coverage"}


def test_two_open_requirements_are_simultaneous():
    g = build(case() + [event(CREATE, "o2", 2)])
    item = evaluate(g)["R17"]["anchors"][0]
    assert {"offer_file", "link_register"} <= set(item["requests"])


def test_confirmation_discharges_only_link_request():
    g = build(case() + [event(CREATE, "o2", 2)])
    f = fact(g, target="c")
    panel = run(g, rank=None, register=registry(g, f), feedback=[feedback(g, f)])[
        "rules"
    ]
    for k in ("R03", "R06", "R17"):
        assert "link_register" not in panel[k]["anchors"][0]["requests"]
    assert "offer_file" in panel["R17"]["anchors"][0]["requests"]


def test_unknown_lifecycle_is_not_a_completed_call():
    rows = [
        event("W_Call after offers", "phone", 1) | {LIFE: "not-a-state"},
        event("A_Validating", "v", 2),
    ]
    item = evaluate(build(rows))["R12"]["anchors"][0]
    assert item["observed"] == UNKNOWN
    assert {"contact", "lifecycle"} <= set(item["requests"])


def test_tied_terminal_updates_do_not_flip_decisions():
    terminal = [event(CANCEL, "x", 3, "o1"), event(REFUSE, "y", 3, "o1")]
    base = [event(CREATE, "o1", 1), event("A_Cancelled", "a", 2)]
    out = [evaluate(build(base + list(pair))) for pair in permutations(terminal)]
    assert out[0] == out[1]
    assert out[0]["R22"]["observed"] in {CONFLICT, UNKNOWN}
