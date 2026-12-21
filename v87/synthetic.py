"""Isolated offline fixtures. Explicit register values, never copied from BPIC."""

from dataclasses import replace

from v5.graph import LIFE
from v80.core import Case
from v82.samples import fixture, row

from . import workflow
from .evidence import Receipt, requests
from .finance import FinancialRecord

REGISTRY = {"export": "process", "clone": "process", "ledger": "accounting"}


def example():
    rows = fixture()[:-2]
    rows[1]["Selected"] = True
    rows.append(
        row(
            "alt",
            "O_Create Offer",
            2,
            MonthlyCost=12,
            OfferedAmount=190,
            CreditScore=62,
            Selected=False,
        )
    )
    return rows


def documents(rows):
    """Pre-written facts from the fictional ledger, using synthetic case bindings."""
    c = Case(rows)
    g = c.graph
    records = []
    for k, eid, value in (
        ("R20", "app", 100),
        ("R14", "o", 100),
        ("R21", "o", 10),
        ("R21", "alt", 12),
    ):
        metadata = FinancialRecord(
            g.case,
            g.revision,
            k,
            eid,
            g.one(eid).time,
            "EUR",
            "v1",
            "export",
            "export-manifest",
            0,
            10,
            "metadata",
        )
        records.extend(
            [
                metadata,
                replace(
                    metadata,
                    source="ledger",
                    document="independent",
                    kind="external",
                    value=value,
                ),
            ]
        )
    links = [
        Receipt(q, "offer-ledger", "acceptance", 0, 10)
        for q in requests(c)[0]
        if q.kind == "link_register" and q.rule == "R14"
    ]
    return records, links


def benchmark():
    rows = example()
    records, links = documents(rows)
    external = next(r for r in records if r.rule == "R14" and r.kind == "external")
    variants = {
        "no_register": ([], [], "unresolved_rule"),
        "money_before_link": (records, [], "unresolved_rule"),
        "money_after_link": (records, links, "corroborated"),
        "metadata_only": (
            [r for r in records if r.kind == "metadata"],
            links,
            "source_required",
        ),
        "same_family": (
            [replace(r, source="clone") if r == external else r for r in records],
            links,
            "source_required",
        ),
        "wrong_currency": (
            [replace(r, currency="USD") if r == external else r for r in records],
            links,
            "source_required",
        ),
        "wrong_version": (
            [replace(r, version="v2") if r == external else r for r in records],
            links,
            "source_required",
        ),
        "disagree_before_link": (
            [replace(r, value=91) if r == external else r for r in records],
            [],
            "conflict",
        ),
        "matched_and_conflicting": (
            [*records, replace(external, document="conflict", value=91)],
            links,
            "conflict",
        ),
    }
    result = {}
    for name, (money, proofs, expected) in variants.items():
        # A closed list of synthetic records acts as a mock trusted custodian.
        known = tuple(money + proofs)
        r = workflow.inspect(
            rows,
            records=money,
            receipts=proofs,
            now=1,
            registry=REGISTRY,
            trusted=known.__contains__,
        )
        received = r["monetary"]["R14"]["state"]
        if received != expected or (
            received == "conflict" and r["decisions"]["R14"] != "UNKNOWN"
        ):
            raise ValueError(
                f"Unexpected synthetic reconciliation for {name}: {received}"
            )
        result[name] = received
    for life in ("start", "schedule", "resume", "suspend", "ate_abort"):
        sample = fixture()[:-2]
        sample[4][LIFE] = life
        queries = requests(Case(sample))[0]
        ticket = next(q for q in queries if q.kind == "no_completed_call_since_opening")
        doc = Receipt(ticket, "call-ledger", "certified-interval", 0, 10)
        after = workflow.inspect(
            sample, now=1, receipts=[doc], trusted=lambda r, d=doc: r == d
        )
        if (
            after["decisions"]["R12"] != "VIOLATION"
            or after["legal_verdict"] is not None
        ):
            raise ValueError("Unexpected synthetic call check")
        result["absent_after_" + life] = "technical_counterexample"
    return result
