"""Report source coverage separately from executable checks and case outcomes."""

import json
import re
from collections import Counter
from pathlib import Path

from src.evaluation.loan_compliance import rule_catalog
from src.loan_vendor.graphcompliance_common import checked_span

# Evidence to request for each article of the original 2008/48/EC. These are
# research annotations. The primary text and operative exceptions govern review.
EVIDENCE = {
    1: ("scope_reference", "Purpose and national implementing provisions"),
    2: (
        "scope_reference",
        "Credit type, amount, security, duration, charges, national options and exclusions",
    ),
    3: (
        "scope_reference",
        "Contract, parties, consumer purpose, and definitions for the product",
    ),
    4: (
        "document_review",
        "Published advertisement, example credit terms and ancillary services",
    ),
    5: (
        "document_review",
        "Applicable pre-contract information form, contents, delivery and binding record, channel and exceptions",
    ),
    6: (
        "document_review",
        "Special product regime, applicable disclosure form, contents, delivery and binding record",
    ),
    7: ("scope_reference", "Role of the intermediary and any ancillary capacity"),
    8: (
        "document_review",
        "Credit assessment and information used, agreement, and any agreed significant increase",
    ),
    9: (
        "document_review",
        "Database consultation, reasons for refusal, communication to consumer and applicable exclusions",
    ),
    10: (
        "document_review",
        "Contract version, durable medium, copy receipt by each party, required terms or requested statement",
    ),
    11: (
        "document_review",
        "Contract terms, rate changes and corresponding notices including dates, medium and amounts",
    ),
    12: (
        "document_review",
        "Overdraft agreement, dated account statements, rate and charge notices",
    ),
    13: (
        "document_review",
        "Open-ended agreement, termination request or notice, grounds and delivery records",
    ),
    14: (
        "document_review",
        "Agreement, delivered terms, dispatch of withdrawal, subsequent payments and relevant exceptions",
    ),
    15: (
        "document_review",
        "Linked agreement, purchase, withdrawal or non-performance and redress history",
    ),
    16: (
        "document_review",
        "Early repayment, cost reduction, compensation calculation, national options and exceptions",
    ),
    17: (
        "document_review",
        "Assignment, continuing servicer, consumer notification and defence records",
    ),
    18: (
        "document_review",
        "Current account terms, duration and size of overrunning, charges and notices",
    ),
    19: (
        "document_review",
        "Cash flows, dates, credit charges and assumptions used to calculate the APR",
    ),
    20: (
        "institutional",
        "Supervisory authority and national supervisory arrangements",
    ),
    21: (
        "document_review",
        "Intermediary mandate, consumer fee agreement, advertising and disclosures to creditor",
    ),
    22: (
        "institutional",
        "Implementing legislation, contractual protections, choice of law and anti-circumvention provisions",
    ),
    23: ("institutional", "National penalty and enforcement framework"),
    24: (
        "institutional",
        "Out-of-court redress arrangements and cooperation between bodies",
    ),
    25: ("institutional", "Commission committee procedure"),
    26: (
        "institutional",
        "Member State notifications of regulatory choices to the Commission",
    ),
    27: (
        "institutional",
        "Publication and application of national implementing measures and Commission review",
    ),
    28: (
        "institutional",
        "National currency conversion rules and applicable historical exchange rates",
    ),
    29: ("scope_reference", "Repeal date and relevant legal instrument"),
    30: (
        "scope_reference",
        "Agreement date, national commencement date and open-ended agreement status",
    ),
    31: ("scope_reference", "Official Journal publication and entry into force"),
    32: ("institutional", "Addressees of the Directive"),
}

# Where paragraphs within one article need substantially different evidence.
PARAGRAPH_EVIDENCE = {
    "Art2(2)": "Product, collateral, credit amount and contractual exclusions listed in points (a) onwards",
    "Art2(3)": "Overdraft facility type and repayment terms",
    "Art2(4)": "Overrunning classification and relevant national implementation",
    "Art2(5)": "Organisation characteristics and whether the Member State exercised the option",
    "Art2(6)": "Arrears, rescheduling agreement, consumer protections and national option",
    "Art5(2)": "Telephone recording, disclosure script and circumstances of voice communication",
    "Art5(3)": "Consumer request, remote channel capability, contract time and subsequent delivery",
    "Art5(4)": "Consumer request for a draft, response, charges and creditor's willingness to proceed",
    "Art5(5)": "Special repayment structure and warning in the pre-contract information",
    "Art5(6)": "Explanations provided to the individual consumer and relevant national arrangements",
    "Art6(2)": "National option concerning APR disclosure for this overdraft",
    "Art6(3)": "Product regime, termination information and any applicable repayment disclosures",
    "Art6(4)": "Voice call, consumer request and information communicated",
    "Art6(5)": "Overdraft terms, immediate availability, communications channel and disclosed information",
    "Art6(6)": "Request for draft agreement, copy supplied and decision to proceed",
    "Art6(7)": "Consumer-requested distance agreement, channel capability and subsequent contractual information",
    "Art8(2)": "Agreed increase, amount and significance, updated financial information and a linked assessment",
    "Art9(1)": "Cross-border database access conditions and treatment of creditors",
    "Art9(2)": "Database-based reason for rejection, information given, time of communication and charge",
    "Art9(3)": "Legal prohibition or public-policy exception to disclosure",
    "Art10(1)": "Durable agreement and evidence that each contracting party received a copy",
    "Art10(2)": "Executed agreement and evidence for each specified item in points (a) through (v)",
    "Art10(3)": "Amortisation request, applicability of point (i), statement delivered and absence of charge",
    "Art10(4)": "Credit structure and contractual statement about repayment of the total amount",
    "Art10(5)": "Overdraft regime and contract items specified in the paragraph",
    "Art11(2)": "Periodic notice agreement, public reference rate and availability of the new rate",
    "Art12(1)": "Overdraft statements, regularity, durable medium and itemised contents",
    "Art12(2)": "Increase in rate or charges, notice, effective dates and agreed exception",
    "Art13(1)": "Open-end contract, identity of terminating party, charges and notice periods",
    "Art13(2)": "Contractual right to suspend drawdown, grounds, notification and any justified exception",
    "Art14(2)": "Linked agreement, national waiting period and explicit request for early performance",
    "Art14(3)": "Notification and dispatch, drawdown, repayment of principal and interest and dates",
    "Art14(4)": "Ancillary service agreement and connection to credit withdrawn from",
    "Art14(6)": "Notarial agreement and national option concerning application of the right",
    "Art15(1)": "Withdrawal from supply contract and existence of a linked credit agreement",
    "Art15(2)": "Non-supply or non-conformity, pursuit of supplier remedies and national conditions",
    "Art16(1)": "Actual early repayment and reduction in interest and remaining costs",
    "Art16(2)": "Early repayment date, remaining term, fixed rate and compensation calculation",
    "Art16(3)": "Insurance, overdraft or non-fixed-rate circumstances excluding compensation",
    "Art16(4)": "National threshold or exceptional compensation option and proof of loss",
    "Art16(5)": "Compensation compared with interest payable over the remaining period",
    "Art17(2)": "Assignment notice and evidence of whether original creditor continued servicing",
    "Art18(2)": "Significant overrunning, duration, rate, charges and date and contents of notice",
    "Art30(2)": "Existing open-end agreement and specified provisions extended by the Member State",
}


def point_offsets(text):
    """Index printed alphabetical list labels. Require a sequence, exclude inline cross-references."""
    points = {}
    for match in re.finditer(r"(?:[:;.]\s*(?:and\s+|or\s+)?)\(([a-z])\)\s+", text):
        if ord(match[1]) == ord("a") + len(points):
            points[match[1]] = match.start(1) - 1
    return points


def component_index(kg, reviews=None):
    """Resolve documentary annotations onto exact source offsets; preserve review provenance."""
    source = {
        n["id"]: n["props"]["text"]
        for n in kg["policy"]["nodes"]
        if n["label"] in ("Article", "Paragraph") and n["props"].get("text")
    }
    catalog = rule_catalog(kg["policy"], kg.get("rule_catalog"))
    defaults = rule_catalog(kg["policy"])
    path = Path(__file__).resolve().parents[2] / "configs/loan_components.json"
    components = {}
    review_status = {}
    for draft in json.loads(path.read_text(encoding="utf8")):
        clause = draft["clause"]
        text = source.get(clause, "")
        quote = draft["quote"]
        if text.count(quote) != 1:
            continue  # A different source edition or a synthetic fixture.
        if draft["kind"] == "executable" and catalog.get(clause) != defaults.get(
            clause
        ):
            continue
        start = text.index(quote)
        components.setdefault(clause, []).append(
            dict(draft, span=[start, start + len(quote)], provenance="project_draft")
        )
    if reviews is None:
        return components, review_status
    if reviews.get("source_sha256") != kg["source_sha256"] or not isinstance(
        reviews.get("reviews"), list
    ):
        raise ValueError(
            "Component review must identify the exact legal source and supply reviews"
        )
    for record in reviews["reviews"]:
        clause = record["clause"]
        if (
            clause not in source
            or clause in review_status
            or not record["reviewer"].strip()
            or type(record["exhaustive"]) is not bool
            or not isinstance(record["components"], list)
            or not record["basis"].strip()
        ):
            raise ValueError(f"Invalid or duplicate clause review: {clause}")
        entries = []
        seen = set()
        for item in record["components"]:
            if (
                not item["id"].strip()
                or item["id"] in seen
                or item["kind"]
                not in (
                    "executable",
                    "document_review",
                    "scope_review",
                    "institutional",
                    "reference",
                )
                or not item["description"].strip()
                or not item["quote"].strip()
                or item.get("span") is None
                or (item["kind"] == "executable" and clause not in catalog)
            ):
                raise ValueError(f"Invalid component in {clause}")
            checked_span(item["span"], source[clause], clause, item["quote"])
            seen.add(item["id"])
            entries.append(dict(item, clause=clause, provenance="reviewed"))
        review_status[clause] = {
            k: record[k] for k in ("reviewer", "basis", "exhaustive")
        }
        # A partial review keeps unmatched drafts visible; an exhaustive review replaces them.
        drafts = (
            []
            if record["exhaustive"]
            else [d for d in components.get(clause, []) if d["id"] not in seen]
        )
        components[clause] = entries + drafts
    return components, review_status


def inventory(kg, mapping, reviews=None):
    graph = kg["policy"]
    catalog = rule_catalog(graph, kg.get("rule_catalog"))
    reference_path = (
        Path(__file__).resolve().parents[2] / "data/review/loan_rule_reference.json"
    )
    reference = json.loads(reference_path.read_text(encoding="utf8"))
    historical = {}
    if kg["source_sha256"] == reference["joined_to_source_sha256"]:
        for item in reference["items"]:
            clause = item["article_id"].replace("Article ", "Art", 1)
            historical.setdefault(clause, []).append(item)
    components, review_status = component_index(kg, reviews)
    rows = []
    articles = set()
    for node in graph["nodes"]:
        clause, source = node["id"], node["props"]
        match = re.fullmatch(r"Art(\d+)(?:\(\d+\))?", clause)
        if not match or not source.get("text"):
            continue
        number = int(match[1])
        articles.add(number)
        classification, evidence = EVIDENCE.get(
            number, ("unclassified", "Review the source")
        )
        offsets = source.get("point_offsets")
        if offsets is None:
            offsets = point_offsets(source["text"])
        if any(
            source["text"][offset : offset + 3] != f"({letter})"
            for letter, offset in offsets.items()
        ):
            raise ValueError(f"Printed list marker differs from source in {clause}")
        row = {
            "clause": clause,
            "text": source["text"],
            "point_offsets": offsets,
            "review_category": classification,
            "evidence_to_request": PARAGRAPH_EVIDENCE.get(clause, evidence),
            "executable_component": catalog.get(clause),
            "components": components.get(clause, []),
            "component_review": review_status.get(clause),
            "historical_rule_items": historical.get(clause, []),
        }
        starts = list(offsets.items())
        row["printed_points"] = [
            {
                "id": f"{clause}({letter})",
                "span": [
                    start,
                    starts[i + 1][1] if i + 1 < len(starts) else len(source["text"]),
                ],
            }
            for i, (letter, start) in enumerate(starts)
        ]
        if clause in catalog:
            row["role_channels"] = {
                role: mapping[role].model_dump() for role in catalog[clause]["roles"]
            }
            row["unmapped_roles"] = [
                r for r in catalog[clause]["roles"] if mapping[r].activity is None
            ]
            row["unapproved_roles"] = [
                r for r in catalog[clause]["roles"] if not mapping[r].approved
            ]
        rows.append(row)
    annexes = kg.get("annexes", {})
    return {
        "historical_rule_reference": {
            "unit": reference["reference_unit"],
            "original_sha256": reference["original_sha256"],
            "matched_items": sum(len(r["historical_rule_items"]) for r in rows),
            "counts_by_kind": dict(
                Counter(i["kind"] for r in rows for i in r["historical_rule_items"])
            ),
        },
        "directive": kg["directive"],
        "source_sha256": kg["source_sha256"],
        "article_numbers": sorted(articles),
        "missing_articles": sorted(set(EVIDENCE) - articles),
        "annexes_present": list(annexes),
        "missing_annexes": sorted({"I", "II", "III"} - annexes.keys()),
        "source_units": len(rows),
        "units_with_executable_component": len(catalog),
        "components_with_all_role_mappings_approved": sum(
            r["executable_component"] is not None and not r["unapproved_roles"]
            for r in rows
        ),
        "source_units_with_exhaustive_component_review": sum(
            r["exhaustive"] for r in review_status.values()
        ),
        "printed_points_indexed": sum(len(row["printed_points"]) for row in rows),
        "review_categories": dict(Counter(r["review_category"] for r in rows)),
        "units": rows,
    }
