"""Public graph and evidence contract. All witnesses here are fictitious."""

import pytest

from v5.evidence import Register
from v5.feedback import bind_reply
from v5.graph import ACT, CASE, CREATE, LIFE, TIME, Graph, key
from v5.pipeline import run


def event(name, id_, day, owner=None, **kw):
    return {
        CASE: "a",
        ACT: name,
        TIME: f"2020-01-{day:02d}T00:00:00Z",
        LIFE: "complete",
        "EventID": id_,
        "OfferID": owner,
        **kw,
    }


def case():
    return [
        event(CREATE, "o1", 1, MonthlyCost=12, NumberOfTerms=12),
        event("O_Created", "e", 2),
        event("O_Sent (mail and online)", "s", 3, "o1"),
        event("O_Accepted", "c", 4, "o1"),
        event("A_Pending", "p", 5),
    ]


def fact(g, field="OfferID", value="o1", target="e", ref="registry-entry"):
    return {
        "case": g.case,
        "event": target,
        "field": field,
        "value": value,
        "document": ref,
    }


def registry(g, *facts):
    return Register(g.source, "bank-export", list(facts))


def feedback(g, f, issuer="bank-export"):
    return bind_reply(
        dict(**f, reviewer="P007", revision=g.revision), g.source, issuer, f
    )


def suggest(g, e):
    return ["o1"]


def test_no_neural_self_confirmation():
    g = Graph.build(case(), key("export"))
    a = run(g, rank=suggest)
    b = run(g, rank=None)
    assert len(a["rules"]) == 22
    assert a["rules"] == b["rules"]
    assert a["suggestions"][0]["offer"] == "o1"
    assert a["rules"]["R05"]["status"] == "UNKNOWN"
    assert a["legal_verdict"] is None and a["review"]["demands"]
    assert a["revision"] == g.revision


def test_independent_evidence_auto_reruns_without_mutation():
    rows = case()
    g = Graph.build(rows, key("export"))
    f = fact(g)
    r = run(g, rank=suggest, register=registry(g, f))
    assert r["rules"]["R05"]["observed"] == "SATISFIED"
    assert r["rules"]["R05"]["supported"] == "UNKNOWN"
    assert r["revision"] != g.revision and rows[1]["OfferID"] is None
    assert r["history"][0]["changes"]["R05"]["before"]["status"] == "UNKNOWN"
    assert r["history"][0]["document"] == "registry-entry"
    assert not r["suggestions"]
    assert r["review"]["joint_cost"] <= r["review"]["independent_cost"]


def test_manual_revision_and_replay():
    g = Graph.build(case(), key("export"))
    f = fact(g)
    value = fact(g, "CreditScore", 400, "o1", "contract")
    reg = registry(g, f, value)
    reply = feedback(g, f)
    a = run(g, rank=None, register=reg, feedback=[reply])
    assert a["history"][0]["reviewer"] == "P007"
    second = feedback(g, value) | {"revision": a["revision"]}
    b = run(g, rank=None, register=reg, feedback=[reply, second])
    assert b["rules"]["R17"]["observed"] == "SATISFIED"
    assert len(b["history"]) == 2 and b == run(
        g, rank=None, register=reg, feedback=[reply, second]
    )
    with pytest.raises(ValueError):
        run(g, rank=None, register=reg, feedback=[reply, reply])


@pytest.mark.parametrize(
    "mutation",
    [
        {"case": "b"},
        {"field": "bad"},
        {"value": "o2"},
        {"event": "s"},
        {"revision": "random"},
        {"reviewer": ""},
        {"document": "other"},
    ],
)
def test_invalid_submission_fails_closed(mutation):
    g = Graph.build(case(), key("export"))
    f = fact(g)
    with pytest.raises(ValueError):
        run(g, rank=None, register=registry(g, f), feedback=[feedback(g, f) | mutation])


def test_refuse_conflicting_register():
    g = Graph.build(case(), key("export"))
    with pytest.raises(ValueError):
        run(
            g,
            rank=suggest,
            register=registry(g, fact(g), fact(g, value="o2", ref="other")),
        )


@pytest.mark.parametrize(
    "mode", ["time", "duplicate", "lifecycle", "cross_case", "closed", "missing_source"]
)
def test_unverifiable_suggestions_never_change_graph(mode):
    rows = case()
    if mode == "time":
        rows[1][TIME] = rows[0][TIME]
    if mode == "duplicate":
        rows.append(event("O_Created", "e", 7))
    if mode == "lifecycle":
        rows[1][LIFE] = "start"
    if mode == "cross_case":
        rows[0]["EventID"] = "o2"
    if mode == "closed":
        rows.insert(1, event("O_Refused", "r", 1, "o1"))
    g = Graph.build(rows, key("export"))
    reg = None if mode == "missing_source" else registry(g, fact(g))
    r = run(g, rank=suggest, register=reg)
    assert r["revision"] == g.revision and not r["history"]
