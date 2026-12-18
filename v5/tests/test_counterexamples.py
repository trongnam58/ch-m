"""Proposed regression contracts on synthetic cases only. Deliberately red on audited v5-dev."""

from itertools import permutations

import pytest

from v5.evidence import Register, check_link
from v5.graph import ACCEPT, CANCEL, CREATE, LIFE, PENDING, REFUSE, SENT, Graph, key
from v5.pipeline import DirectLookup, run
from v5.symbolic import evaluate
from v5.tests.test_loop import case, event, fact, feedback, registry


def build(rows):
    return Graph.build(rows, key("synthetic-only", rows))


def accepted(owner="o1"):
    return [
        event(CREATE, owner, 1, CreditScore=0),
        event(ACCEPT, "a", 3, owner),
        event(PENDING, "p", 5),
    ]


@pytest.mark.parametrize("negative", [CANCEL, REFUSE])
@pytest.mark.parametrize("mode", ["direct", "mlp"])
def test_atomic_links(negative, mode):
    observed = []
    for pair in permutations([event(ACCEPT, "a", 2), event(negative, "b", 2)]):
        g = build(
            [event(CREATE, "o1", 1, CreditScore=0), *pair, event(PENDING, "p", 5)]
        )
        reg = registry(g, fact(g, target="a"), fact(g, target="b", ref="second"))
        r = run(
            g, register=reg, **({"rank": DirectLookup(reg)} if mode == "direct" else {})
        )
        observed.append(
            ([x["event"] for x in r["history"]], r["rules"]["R17"]["supported"])
        )
    assert all(
        not edits and state in {"UNKNOWN", "CONFLICT"} for edits, state in observed
    ), observed


def test_preserve_independent_rules():
    outcomes = []
    for triplet in permutations(
        [event(ACCEPT, "aa", 3), event(CANCEL, "bb", 3), event("O_Created", "cc", 3)]
    ):
        g = build(
            [
                event("A_Create Application", "z", 1, **{"case:RequestedAmount": 300}),
                event(CREATE, "o1", 1, CreditScore=0),
                event(CREATE, "o2", 2),
                *triplet,
                event(SENT, "ss", 4, "o2"),
                event(PENDING, "p", 5),
            ]
        )
        reg = registry(
            g,
            fact(g, target="aa"),
            fact(g, target="bb", ref="r2"),
            fact(g, target="cc", value="o2", ref="r3"),
        )
        r = run(g, register=reg, rank=DirectLookup(reg))
        assert (
            r["rules"]["R20"]["supported"]
            == r["rules"]["R05"]["observed"]
            == "SATISFIED"
        )
        outcomes.append(sorted(x["event"] for x in r["history"]))
    assert all(xs == ["cc"] for xs in outcomes), outcomes


def test_already_linked_terminal_conflict():
    g = build(accepted() + [event(REFUSE, "b", 4)])
    reg = registry(g, fact(g, target="b"))
    r = run(g, rank=DirectLookup(reg), register=reg)
    assert r["rules"]["R17"]["supported"] in {"UNKNOWN", "CONFLICT"}, r["suggestions"]


def test_manual_must_check_other_register_facts():
    g = build(
        [
            event(CREATE, "o1", 1, CreditScore=0),
            event(ACCEPT, "a", 2),
            event(REFUSE, "b", 3),
            event(PENDING, "p", 5),
        ]
    )
    choice = fact(g, target="a")
    reg = registry(g, choice, fact(g, target="b", ref="second"))
    try:
        r = run(g, rank=None, register=reg, feedback=[feedback(g, choice)])
    except ValueError:
        return
    assert not r["history"] and r["rules"]["R17"]["supported"] in {
        "UNKNOWN",
        "CONFLICT",
    }


def test_existing_bad_path_is_not_stronger_than_new_edge():
    g = build(accepted() + [event(SENT, "b", 4, "o1")])
    reason = check_link(g, g.one("a"), "o1", confirm=True)
    assert not reason or evaluate(g)["R17"]["supported"] in {"UNKNOWN", "CONFLICT"}, (
        reason
    )


def test_r06_strongest_evidence_regardless_of_order():
    outcomes = []
    for pair in permutations([event(REFUSE, "r0", 2), event(REFUSE, "r1", 2, "o1")]):
        g = build(accepted() + list(pair))
        outcomes.append(evaluate(g)["R06"]["status"])
    assert outcomes == ["CONFLICT", "CONFLICT"], outcomes


@pytest.mark.parametrize("kind", ["null", "NaN", "none", "<NA>", "mixed", "lifecycle"])
def test_invalid_inputs_do_not_support_strict_claims(kind):
    if kind == "mixed":
        rows = [
            r | {"source": str(i), "version": str(i)} for i, r in enumerate(accepted())
        ]
    elif kind == "lifecycle":
        rows = accepted() + [event(ACCEPT, "second", 2) | {LIFE: "???"}]
    else:
        rows = accepted(kind)
    try:
        g = build(rows)
    except ValueError:
        return
    assert evaluate(g)["R17"]["supported"] in {"UNKNOWN", "CONFLICT"}


def test_score_evidence_is_field_scoped():
    g = build(case())
    f = fact(g, "CreditScore", 420, "o1", "SCORE_ONLY")
    r = run(g, rank=None, register=registry(g, f), feedback=[feedback(g, f)])
    cited = {
        k
        for k, row in r["rules"].items()
        if any("SCORE_ONLY" in d["documents"] for d in row["anchors"])
    }
    assert cited == {"R17"}, sorted(cited)


def test_numeric_feedback_matches_browser_encoding():
    g = build(case())
    f = fact(g, "CreditScore", 420.0, "o1", "SCORE_ONLY")
    reply = feedback(g, f) | {"value": 420}
    r = run(g, rank=None, register=registry(g, f), feedback=[reply])
    assert len(r["history"]) == 1


def test_review_context_distinguishes_different_issuers():
    g = build(case())
    f = fact(g, "CreditScore", 420, "o1", "SCORE_ONLY")
    reply = feedback(g, f)
    first = run(
        g, rank=None, register=Register(g.source, "issuer-a", [f]), feedback=[reply]
    )
    try:
        second = run(
            g, rank=None, register=Register(g.source, "issuer-b", [f]), feedback=[reply]
        )
    except ValueError:
        return
    assert not first["history"] or not second["history"], (
        "Same feedback accepted for both issuers"
    )


def test_completed_checks_should_not_request_same_link_again():
    g = build([event(CREATE, "o2", 1), *case()])
    f = fact(g, target="c")
    r = run(g, rank=None, register=registry(g, f), feedback=[feedback(g, f)])
    stale = [
        x["rule"]
        for x in r["review"]["demands"]
        if x["rule"] in {"R03", "R06"} and ("link_register", "o1") in x["selected"]
    ]
    assert not stale, stale
