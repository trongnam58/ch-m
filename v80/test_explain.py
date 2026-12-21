from v55.controls import cases, event
from v60.policy import Grant

from .core import Case
from .explain import answer, policy_context, project, release_plan, render, schema


def fixture():
    rows = next(
        rows for code, name, rows, state in cases() if name == "bounded_contact"
    )
    return Case(rows), Grant(
        "fixture",
        "auditor",
        "audit",
        True,
        False,
        False,
        frozenset(e["EventID"] for e in rows),
    )


def test_retrieval():
    info = policy_context("R12")
    assert info["clause"] == "Art5(6)" and "Art5(1)" in info["references"]
    assert info["concepts"] and info["technical_only"]
    assert "R17" in str(info["related_rules"]) or "R05" in str(info["related_rules"])


def test_minimal_access():
    case, g = fixture()
    assert release_plan(case, "R12", g)["minimum"] == 0
    from dataclasses import replace

    limited = replace(g, events=g.events - {"call"})
    assert release_plan(case, "R12", limited)["minimum"] == 1
    assert project(case, "R12", limited)["kind"] == "status"
    assert project(case, "R12", g)["kind"] == "exact"
    assert "EventID" not in str(project(case, "R12", g))
    for invalid in (
        replace(g, revoked=True),
        replace(g, case="other"),
        replace(g, assigned=False),
        replace(g, acted=True),
    ):
        assert project(case, "R12", invalid) == {"kind": "withheld"}
        assert release_plan(case, "R12", invalid) == {"kind": "withheld"}
    p0 = replace(g, role="operator", purpose="status")
    assert "evidence" not in project(case, "R12", p0)
    assert answer(case, "Trạng thái R12", g)["rule"] == "R12"
    assert answer(case, "R12 và R15", g) == {"kind": "withheld"}
    assert answer(case, "Kết luận pháp lý R12", g) == {"kind": "withheld"}


def test_second_call():
    from dataclasses import replace

    case, g = fixture()
    rows = [dict(e.values) for e in case.graph.events] + [
        event("allowed", "W_Call after offers", 5)
    ]
    grant = replace(g, events=g.events - {"call"} | {"allowed"})
    assert project(Case(rows), "R12", grant)["kind"] == "exact"


def test_controlled_generation():
    c, g = fixture()
    packet = project(c, "R12", g)
    s = schema(packet)
    obj = {k: f["enum"][0] for k, f in s["properties"].items()}
    assert render(packet, obj)["verified"]
    for field in obj:
        assert not render(packet, obj | {field: "invented"})["verified"]
    assert not render(packet, obj | {"legal_verdict": "ok"})["verified"]
    assert not render(packet, {"fact": []})["verified"]
    assert render({"kind": "withheld"}, obj) == {"kind": "withheld"}
    assert render(packet, None)["mode"] == "local"
