"""End-to-end invariants for independent evidence paths."""

from itertools import permutations, product

import pytest

from v5.evidence import Register
from v5.graph import ACCEPT, CANCEL, CREATE, LIFE, PENDING, REFUSE, Graph, key
from v5.pipeline import DirectLookup, run

from .test_loop import case, event, fact, feedback, registry


def test_active_guard_conflict_and_missing_clock_both_reach_review():
    rows = [
        event(
            "A_Create Application",
            "x",
            1,
            **{"case:ApplicationType": "Limit raise", "time:timestamp": None},
        ),
        event("A_Accepted", "s", 2),
    ]
    g = Graph.build(rows, key("fake"))
    f = fact(g, "case:ApplicationType", "New credit", "x")
    out = run(g, rank=None, register=registry(g, f))
    d = out["rules"]["R13"]["anchors"][0]
    assert d["observed"] == "CONFLICT"
    assert {"chronology", "conflict"} <= set(d["requests"])


def test_equal_link_does_not_escalate_attribute_disagreement():
    rows = case()
    rows[0]["CreditScore"] = 0
    g = Graph.build(rows, key("fake"))
    bad = fact(g, "MonthlyCost", 666, "o1")
    extra = fact(g, target="s")
    original = run(g, rank=None, register=registry(g, bad))
    for pair in permutations((bad, extra)):
        record = run(g, rank=None, register=registry(g, *pair))
        assert original["rules"] == record["rules"]
        assert record["rules"]["R17"]["supported"] == "VIOLATION"
        assert record["rules"]["R21"]["supported"] == "CONFLICT"


@pytest.mark.parametrize("life", ["???", None, "start"])
@pytest.mark.parametrize("side", ["trigger", "target"])
def test_invalid_lifecycle_cannot_establish_a_pair(life, side):
    rows = [
        event("A_Denied", "a", 2),
        event("A_Cancelled", "b", 3),
        event(PENDING, "c", 5),
    ]
    for row in rows[:2] if side == "trigger" else rows[2:]:
        row[LIFE] = life
    rows.append(
        event(
            "A_Create Application", "z", 1, **{LIFE: life, "case:RequestedAmount": 100}
        )
    )
    rules = run(Graph.build(rows, key("fake")), rank=None)["rules"]
    for code in ("R02", "R10", "R20"):
        assert rules[code]["supported"] == "UNKNOWN"
        assert "lifecycle" in rules[code]["anchors"][0]["requests"]


def test_one_valid_issuer_and_one_replay():
    g = Graph.build(case(), key("fake"))
    f = fact(g, "CreditScore", 420, "o1")
    reply = feedback(g, f, issuer="issuer-a")
    assert len(reply) == 9

    def review(issuer):
        return run(
            g, rank=None, register=Register(g.source, issuer, [f]), feedback=[reply]
        )

    ok, other = review("issuer-a"), review("issuer-b")
    assert len(ok["history"]) == 1 and not ok["pending_review"]
    assert not other["history"] and other["pending_review"] == ["issuer_mismatch"]
    assert other["revision"] == g.revision


def test_valid_quarantined_link_does_not_stop_independent_review():
    rows = [
        event(CREATE, "o1", 1),
        event(CREATE, "o2", 1),
        event(ACCEPT, "a", 2),
        event(REFUSE, "b", 3),
        event("O_Created", "c", 2),
    ]
    g = Graph.build(rows, key("fake"))
    bad, other, good = (
        fact(g, target="a"),
        fact(g, target="b"),
        fact(g, value="o2", target="c"),
    )
    reg = registry(g, bad, other, good)
    out = run(
        g, rank=None, register=reg, feedback=[feedback(g, bad), feedback(g, good)]
    )
    assert [f["event"] for f in out["history"]] == ["c"]
    assert out["pending_review"] == ["quarantined_link:a"]
    with pytest.raises(ValueError):
        run(g, rank=None, register=reg, feedback=[feedback(g, bad) | {"value": "o2"}])


@pytest.mark.parametrize("negative", [REFUSE, CANCEL])
def test_terminal_conflicts_cannot_authorize_credit_across_sources(negative):
    for raw_a, raw_b in product([True, False], repeat=2):
        rows = [
            event(CREATE, "o1", 1, CreditScore=0),
            event(ACCEPT, "a", 2, "o1" if raw_a else None),
            event(negative, "b", 3, "o1" if raw_b else None),
            event(PENDING, "p", 5),
            event("A_Create Application", "z", 1, **{"case:RequestedAmount": 100}),
        ]
        for view in (rows, list(reversed(rows))):
            g = Graph.build(view, key("fake"))
            facts = [
                fact(g, target=t) for t, raw in (("a", raw_a), ("b", raw_b)) if not raw
            ]
            reg = registry(g, *facts) if facts else None
            out = run(g, rank=DirectLookup(reg) if reg else None, register=reg)
            assert not out["history"] and out["conflicts"]
            assert out["rules"]["R17"]["supported"] in {"UNKNOWN", "CONFLICT"}
            assert out["rules"]["R20"]["supported"] == "SATISFIED"


@pytest.mark.parametrize("kind", ["guard", "link"])
def test_disputed_eligibility_keeps_review_even_if_raw_rule_inactive(kind):
    if kind == "guard":
        rows = [
            event(
                "A_Create Application", "x", 1, **{"case:ApplicationType": "New credit"}
            )
        ]
        g = Graph.build(rows, key("fake"))
        f = fact(g, "case:ApplicationType", "Limit raise", "x")
        codes = {"R13"}
    else:
        rows = [
            event(CREATE, "o1", 1),
            event(REFUSE, "ref", 2, "o1"),
            event("A_Cancelled", "z", 3),
        ]
        g = Graph.build(rows, key("fake"))
        f = fact(g, value="o2", target="ref")
        codes = {"R11", "R22"}
    out = run(g, rank=None, register=registry(g, f))
    for code in codes:
        rule = out["rules"][code]
        assert rule["status"] == "INACTIVE"
        assert rule["supported"] == rule["observed"] == "CONFLICT"
        assert any(
            d["rule"] == code and "conflict" in d["requirements"]
            for d in out["review"]["demands"]
        )
