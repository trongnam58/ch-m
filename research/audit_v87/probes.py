"""Small offline reproductions. The custodian below attests only invented data."""

import json
from dataclasses import replace

from research.bpic841.utility import audience
from v5.graph import LIFE, catalog
from v80.core import Case
from v82.samples import fixture, row
from v86.workflow import Access, references
from v87 import evidence, integrity, synthetic, workflow


def probe():
    rows = fixture()[:-2]
    rows[4][LIFE] = "start"
    rows.append(row("v2", "A_Validating", 8))
    case = Case(rows)
    docs = tuple(
        evidence.Receipt(q, "fictional", "call-history", 0, 10)
        for q in evidence.requests(case)[0]
        if q.rule == "R12"
    )
    out = {"anchors": len(docs)}
    try:
        workflow.inspect(rows, now=1, receipts=docs, trusted=docs.__contains__)
        out["one_document_multiple_claims"] = "accepted"
    except ValueError as err:
        out["one_document_multiple_claims"] = str(err)
    actual = workflow.inspect(rows, now=1, receipts=docs[:1], trusted=docs.__contains__)
    out["call"] = {
        "after": actual["decisions"]["R12"],
        "before": actual["operator"]["decisions"]["R12"],
        "detail_scope": actual["checked"]["details"]["R12"]["scope"],
        "detail_observed": actual["checked"]["details"]["R12"]["observed"],
        "receipt_retained": "R12" in actual["checked"]["approved"],
        "exception_scheduled": "R12" in actual["exceptions"],
    }
    viewer = audience("SYNTHETIC", frozenset(catalog()), frozenset(case.graph.ids))
    viewer = replace(viewer, fields=frozenset({"activity", "predicate", "lifecycle"}))
    for role, purpose in (
        ("reviewer", "reconcile"),
        ("operator", "status"),
        ("auditor", "audit"),
    ):
        grant = replace(viewer.grant, role=role, purpose=purpose)
        access = Access(replace(viewer, grant=grant), True)
        view = workflow.batch(
            {"SYNTHETIC": rows},
            [access],
            now=1,
            budget=100,
            goal="flags",
            receipts=docs[:1],
            trusted=docs.__contains__,
        )
        out[role] = view["kind"]
        if view["kind"] == "batch":
            visible = view["worklists"][0]
            out["recipient"] = {
                "r12": visible["decisions"]["R12"],
                "cards": len(visible["cards"]),
                "pending_money": visible["finance_pending"],
            }
    rows = synthetic.example()
    records, links = synthetic.documents(rows)
    # Cost and principal of the same offer use inconsistent export metadata.
    mixed = [replace(f, currency="USD") if f.rule == "R14" else f for f in records]
    r = workflow.inspect(
        rows,
        now=1,
        records=mixed,
        receipts=links,
        registry=synthetic.REGISTRY,
        trusted=tuple(mixed + links).__contains__,
    )
    out["currency_by_field"] = {k: x["state"] for k, x in r["monetary"].items()}
    rows[0]["case:RequestedAmount"] = 0
    money, _ = synthetic.documents(rows)
    zero = [
        replace(rec, value=0) if rec.kind == "external" else rec
        for rec in money
        if rec.rule == "R20"
    ]
    r = workflow.inspect(
        rows,
        now=1,
        records=zero,
        trusted=tuple(zero).__contains__,
        registry=synthetic.REGISTRY,
    )
    out["confirmed_zero"] = {
        "raw": r["decisions"]["R20"],
        **r["monetary"]["R20"],
        "asked_again": r["source_queue"].get("R20"),
    }
    original = fixture()[:-2]
    snapshot = integrity.Snapshot(
        "SYNTHETIC",
        "before",
        0,
        10,
        "fixture",
        tuple(integrity.projections(Case(original)).items()),
    )
    partial = [x for x in original if x["EventID"] != "confirm"]
    reduced = workflow.inspect(
        partial,
        now=1,
        snapshot=snapshot,
        batch_id="before",
        trusted=lambda s: s == snapshot,
    )
    out["missing_trigger"] = {
        "before": Case(original).record["decisions"]["R12"],
        "observed": reduced["decisions"]["R12"],
        "mismatch": reduced["exceptions"].get("R12"),
        "matching_decisions": len(reduced["verified_export"]),
        "mismatch_tasks": sum(
            e["source"] == "export_mismatch" for e in reduced["entries"]
        ),
    }
    out["distinct_clauses"] = len({r.clause for r in catalog().values()})
    out["multi_node_references"] = sum(len(references(k)) > 1 for k in catalog())
    return out


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2, sort_keys=True))
