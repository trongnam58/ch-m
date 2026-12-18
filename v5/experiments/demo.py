"""Fabricated data only. This is a walkthrough, not a human trial."""

from ..evidence import Register
from ..feedback import bind_reply
from ..graph import (
    ACCEPT,
    ACT,
    CASE,
    CREATE,
    CREATED,
    LIFE,
    PENDING,
    SENT,
    TIME,
    Graph,
    key,
)
from ..pipeline import run


def demo(dest):
    from ..__main__ import export, write

    events = [
        (CREATE, "demo-A", None),
        (CREATED, "demo-B", None),
        (SENT, "demo-C", "demo-A"),
        (ACCEPT, "demo-D", "demo-A"),
        (PENDING, "demo-E", None),
    ]
    rows = [
        {
            CASE: "DEMO",
            ACT: a,
            TIME: f"2020-01-{i:02}T10:00:00Z",
            LIFE: "complete",
            "EventID": eid,
            "OfferID": owner,
        }
        for i, (a, eid, owner) in enumerate(events, 1)
    ]
    rows[0].update(MonthlyCost=20, NumberOfTerms=12, Selected=True, OfferedAmount=240)
    g = Graph.build(rows, key("SIMULATION", rows))
    first = {
        "case": g.case,
        "event": "demo-B",
        "field": "OfferID",
        "value": "demo-A",
        "document": "DEMO-01",
    }
    second = {
        "case": g.case,
        "event": "demo-A",
        "field": "CreditScore",
        "value": 430,
        "document": "DEMO-02",
    }
    reg = Register(g.source, "SIMULATION", [first, second])
    pending = run(g)
    linked = run(g, register=reg)
    feedback = bind_reply(
        dict(second, reviewer="SIMULATION", revision=linked["revision"]),
        g.source,
        reg.issuer,
        second,
    )
    reviewed = run(g, register=reg, feedback=[feedback])
    stages = {}
    for name, record in (
        ("1-pending", pending),
        ("2-linked", linked),
        ("3-reviewed", reviewed),
    ):
        sub = dest / name
        sub.mkdir()
        export(sub, [record], simulation=True)
        stages[name] = {k: record["rules"][k]["observed"] for k in ("R05", "R17")}
    if len(reviewed["history"]) != 2:
        raise ValueError("Demo did not close the loop")
    write(dest / "demo.json", stages)
    return stages
