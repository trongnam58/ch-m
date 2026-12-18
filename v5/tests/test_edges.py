import ast
import json
from pathlib import Path

import pytest

from v5.__main__ import main, read_log
from v5.evidence import Register, parse_json
from v5.graph import ACT, CASE, CREATE, RESERVED, TIME, Graph, clause_index, key
from v5.pipeline import run
from v5.symbolic import evaluate

from .test_loop import case, event, fact, feedback, registry, suggest


def graph(rows):
    return Graph.build(rows, key("dev"))


def test_independent_reconfirmation_is_scoped_and_not_an_overwrite():
    g = graph(
        [event(CREATE, "other", 1)] + [case()[0] | {"CreditScore": 310}] + case()[1:]
    )
    out = run(g, rank=None)
    assert any(x["event"] == "c" and x["field"] == "OfferID" for x in out["missing"])
    assert out["rules"]["R17"]["observed"] == "UNKNOWN"
    f = fact(g, target="c")
    r = run(g, rank=None, register=registry(g, f), feedback=[feedback(g, f)])
    assert r["rules"]["R17"]["observed"] == "SATISFIED"
    assert r["rules"]["R17"]["supported"] == "UNKNOWN"
    assert r["history"][0]["operation"] == "corroborate"
    assert g.one("c").owner == "o1"
    other = f | {"value": "other"}
    conflicting = run(g, register=registry(g, other))
    assert not conflicting["history"] and conflicting["conflicts"]
    assert conflicting["rules"]["R17"]["supported"] == "CONFLICT"
    with pytest.raises(ValueError):
        run(
            g,
            rank=None,
            register=registry(g, f),
            feedback=[feedback(g, f), feedback(g, f) | {"revision": r["revision"]}],
        )


def test_conflicting_identity_invalidates_all_direct_checks_for_that_offer():
    rows = case()
    rows[1]["OfferID"] = "o1"
    rows.append(rows[3] | {"lifecycle:transition": "suspend"})
    rules = evaluate(graph(rows))
    for code in ("R04", "R05", "R07", "R09", "R18"):
        assert rules[code]["supported"] == "CONFLICT"


def test_missing_time_does_not_remove_request_amount_or_activate_wrong_kind():
    r = event("A_Create Application", "start", 1) | {
        TIME: None,
        "case:RequestedAmount": 125,
        "case:ApplicationType": "New credit",
    }
    rules = evaluate(graph([r]))
    assert rules["R20"]["supported"] == "SATISFIED"
    assert rules["R13"]["status"] == "INACTIVE"


def test_duplicate_terminal_requires_conflict_review():
    rows = [
        event(CREATE, "o1", 1),
        event("A_Cancelled", "x", 2),
        event("O_Cancelled", "y", 3, "o1"),
        event("O_Cancelled", "y", 4, "o1"),
    ]
    assert evaluate(graph(rows))["R22"]["observed"] == "CONFLICT"


def test_runtime_does_not_call_a_historical_engine():
    for path in Path(__file__).resolve().parents[1].glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and not node.level:
                assert not node.module.startswith(("v3", "v4", "src.loan_v"))
            if isinstance(node, ast.Import):
                assert not any(
                    a.name.startswith(("v3", "v4", "src.loan_v")) for a in node.names
                )


def test_graph_rules_and_provenance():
    g = graph(case())
    assert all(clause_index()[r.clause]["text"] for r in g.rules.values())
    edges = list(g.edges())
    assert ("R17", "REFERENCES", "Art8(1)") in edges
    assert sum(e[1] == "HAS_EVENT" for e in edges) == 5
    f = fact(g)
    result = run(g, rank=suggest, register=registry(g, f))
    assert (g.one("e").uid, "SUPPORTED_BY", "document:registry-entry") in result[
        "graph"
    ]
    assert result["rules"]["R05"]["anchors"][0]["documents"] == ["registry-entry"]
    assert (
        result["rules"]["R05"]["proof_sha256"]
        != run(g, rank=None)["rules"]["R05"]["proof_sha256"]
    )


def test_missing_identity_false_order_and_ambiguous_clock():
    rows = case()
    rows[1]["EventID"] = None
    assert evaluate(graph(rows))["R05"]["status"] == "UNKNOWN"
    rows = case()
    rows[1]["OfferID"] = "o1"
    rows[1][TIME] = rows[0][TIME]
    assert evaluate(graph(rows))["R04"]["status"] == "UNKNOWN"
    rows[0][TIME] = rows[3][TIME]
    assert evaluate(graph(rows))["R04"]["status"] == "CONFLICT"
    rows[0][TIME] = None
    assert evaluate(graph(rows))["R04"]["status"] == "UNKNOWN"


def test_cross_case_and_input_guards(tmp_path):
    with pytest.raises(ValueError):
        graph([])
    with pytest.raises(ValueError):
        graph(case() + [event(CREATE, "extra", 5) | {CASE: "b"}])
    with pytest.raises(ValueError):
        graph([case()[0] | {ACT: " "}])
    with pytest.raises(ValueError):
        graph([case()[0] | {"EventID": 1}])
    with pytest.raises(ValueError):
        graph([case()[0] | {"CreditScore": float("inf")}])
    with pytest.raises(ValueError):
        graph([case()[0] | {"CreditScore": [123]}])
    with pytest.raises(ValueError):
        evaluate(graph(case()), "unknown")
    with pytest.raises(ValueError):
        read_log(tmp_path / "no-such-file", RESERVED)
    with pytest.raises(ValueError):
        parse_json('{"issuer":1,"issuer":2}')


@pytest.mark.parametrize(
    "field,value",
    [
        ("Selected", "true"),
        ("CreditScore", True),
        ("CreditScore", float("inf")),
        ("bad", 23),
        ("OfferID", " "),
    ],
)
def test_no_coercion(field, value):
    g = graph(case())
    with pytest.raises(ValueError):
        registry(g, fact(g, field, value))


def test_no_overwrite_no_auto_impersonation():
    g = graph(case())
    f = fact(g, "MonthlyCost", 400, "o1")
    with pytest.raises(ValueError):
        run(g, register=registry(g, f), feedback=[feedback(g, f)])
    f = fact(g)
    with pytest.raises(ValueError):
        run(g, feedback=[feedback(g, f)])
    with pytest.raises(ValueError):
        run(g, register=Register("wrong", "test", [f]))
    with pytest.raises(ValueError):
        run(
            g, register=registry(g, f), feedback=[feedback(g, f) | {"reviewer": "auto"}]
        )
    with pytest.raises(ValueError):
        run(g, register=registry(g, f), feedback=[feedback(g, f) | {"extra": True}])


def test_unknown_and_diagnostics_cannot_become_legal_verdict():
    g = graph([event("A_Validating", "v", 1), event("W_Call incomplete files", "w", 2)])
    out = run(g, rank=None)
    assert out["probes"]["R25"]["technical_only"] == "SATISFIED"
    assert out["probes"]["R25"]["decision"] == "UNKNOWN"
    assert out["probes"]["R30"]["technical_only"] == "INACTIVE"
    assert out["legal_verdict"] is None
    assert set(out["rules"]).isdisjoint(out["probes"])


def test_absent_field_differs_from_zero():
    a, b = case(), case()
    b[0]["CreditScore"] = 0
    assert evaluate(graph(a))["R17"]["supported"] == "UNKNOWN"
    assert evaluate(graph(b))["R17"]["supported"] == "VIOLATION"
    assert evaluate(graph(a))["R20"]["supported"] == "UNKNOWN"


def test_demo_isolated(tmp_path):
    main(["demo", "--output", str(tmp_path / "simulation")])
    path = tmp_path / "simulation/3-reviewed"
    assert json.loads((path / "summary.json").read_bytes())["simulation"]
    record = json.loads((path / "records.jsonl").read_bytes())
    assert record["rules"]["R17"]["observed"] == "SATISFIED"
    assert record["rules"]["R17"]["supported"] == "UNKNOWN"
    assert len(record["history"]) == 2
