"""Measure raw event observability in an Art8(1) annotation packet."""

import argparse
import csv
import hashlib
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.evaluation.loan_compliance import iter_evidence_graphs
from src.kg.loan_reasoner import credit_screening


def witnesses(events):
    return json.dumps(
        [[e["EventID"], e["time:timestamp"]] for e in events], ensure_ascii=False
    )


def audit(packet, output):
    protocol = json.loads((packet / "protocol.json").read_text(encoding="utf8"))
    evidence = packet / "evidence.jsonl"
    with evidence.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
    if (
        set(protocol["clauses"]) != {"Art8(1)"}
        or checksum != protocol["evidence_sha256"]
    ):
        raise ValueError("Expected the original evidence of an Art8(1) packet")
    if protocol["supplement_sha256"] or protocol["event_links_sha256"]:
        raise ValueError("This pilot audit measures the original event log alone")
    cases = [
        json.loads(line) for line in evidence.read_text(encoding="utf8").splitlines()
    ]
    case_ids = [case["case_id"] for case in cases]
    if len(set(case_ids)) != len(cases) or sorted(case_ids) != sorted(
        protocol["selected_case_ids"]
    ):
        raise ValueError("Application IDs differ from the sampling protocol")

    events_total = accepted_total = validation_linked = accepted_linked = 0
    offers_per_case, lifecycles, patterns = Counter(), Counter(), Counter()
    rows = []
    screening_rows, application_rows = [], []
    pending_patterns, offer_patterns, matched_case_patterns = (
        Counter(),
        Counter(),
        Counter(),
    )
    other_offer_only = accepted_triggers = accepted_offers = 0
    for case in cases:
        events = case["events"]
        events_total += len(events)
        offers_per_case[len(case["offers"])] += 1
        (graph,) = iter_evidence_graphs(pd.DataFrame(events), {}, {})
        screening = credit_screening(graph, case["offers"])
        pending = screening["application_pending"]
        pending_patterns.update(hit["pattern"] for hit in pending)
        application_rows.append(
            {
                "case_id": case["case_id"],
                "offers_in_application": len(case["offers"]),
                "pending_events": len(pending),
                "pending_evidence": json.dumps(pending, ensure_ascii=False),
                "unlinked_acceptances": json.dumps(
                    screening["unlinked_acceptances"], ensure_ascii=False
                ),
            }
        )
        tasks = [e for e in events if e["concept:name"] == "W_Validate application"]
        lifecycles.update(e["lifecycle:transition"] for e in tasks)
        completed = [e for e in tasks if e["lifecycle:transition"] == "complete"]
        accepted = [
            e
            for e in events
            if e["concept:name"] == "O_Accepted"
            and e["lifecycle:transition"] == "complete"
        ]
        accepted_total += len(accepted)
        validation_linked += sum(e["OfferID"] in case["offers"] for e in completed)
        accepted_linked += sum(e["OfferID"] in case["offers"] for e in accepted)
        pattern = (
            ("both" if accepted else "validation_only")
            if completed
            else ("acceptance_only" if accepted else "neither")
        )
        patterns[pattern] += 1
        for offer in case["offers"]:
            hits = screening["accepted_offers"].get(offer, [])
            accepted_offers += bool(hits)
            accepted_triggers += len(hits)
            for hit in hits:
                offer_patterns[hit["offer_screen"]["pattern"]] += 1
                matched_case_patterns[hit["application_screen"]["pattern"]] += 1
                other_offer_only += hit["positive_witnesses_only_on_other_offers"]
            for hit in hits or [None]:
                screening_rows.append(
                    {
                        "case_id": case["case_id"],
                        "offer_id": offer,
                        "offers_in_application": len(case["offers"]),
                        "accepted_at": hit["trigger"]["timestamp"] if hit else None,
                        "case_pattern": hit["application_screen"]["pattern"]
                        if hit
                        else None,
                        "offer_pattern": hit["offer_screen"]["pattern"]
                        if hit
                        else None,
                        "positive_only_on_other_offers": hit[
                            "positive_witnesses_only_on_other_offers"
                        ]
                        if hit
                        else None,
                        "question": hit["review_question"]
                        if hit
                        else "Chưa quan sát thấy O_Accepted gắn với offer này.",
                        "witnesses": json.dumps(hit, ensure_ascii=False)
                        if hit
                        else None,
                    }
                )
            w = [e for e in completed if e["OfferID"] == offer]
            o = [e for e in accepted if e["OfferID"] == offer]
            rows.append(
                {
                    "case_id": case["case_id"],
                    "offer_id": offer,
                    "offers_in_application": len(case["offers"]),
                    "accepted_raw_offer": witnesses(o),
                    "completed_validation_raw_offer": witnesses(w),
                    "completed_validation_missing_offer_in_application": witnesses(
                        [e for e in completed if not e["OfferID"]]
                    ),
                    "both_candidates_on_raw_offer_id": bool(w and o),
                }
            )
    summary = {
        "evidence_sha256": checksum,
        "applications": len(cases),
        "offers": len(rows),
        "events": events_total,
        "offers_per_application_histogram": dict(offers_per_case),
        "application_patterns": dict(patterns),
        "validation_lifecycle_events": dict(lifecycles),
        "validation_complete_events_with_offer_id": validation_linked,
        "accepted_complete_events": accepted_total,
        "accepted_complete_events_with_offer_id": accepted_linked,
        "offers_with_both_candidates_on_raw_offer_id": sum(
            r["both_candidates_on_raw_offer_id"] for r in rows
        ),
        "score_screening": {
            "applications_with_pending": sum(
                bool(r["pending_events"]) for r in application_rows
            ),
            "pending_events_by_application_pattern": dict(pending_patterns),
            "accepted_offers": accepted_offers,
            "linked_acceptance_events": accepted_triggers,
            "accepted_events_by_application_pattern": dict(matched_case_patterns),
            "accepted_events_by_exact_offer_pattern": dict(offer_patterns),
            "accepted_events_with_positive_witnesses_only_on_other_offers": other_offer_only,
        },
    }
    if not rows or output.exists():
        raise ValueError("Expected at least one offer and a new output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp) / "audit"
        work.mkdir()
        for name, records in (
            ("offer_review.csv", rows),
            ("credit_screening.csv", screening_rows),
            ("application_screening.csv", application_rows),
        ):
            with (work / name).open("w", encoding="utf8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=records[0])
                writer.writeheader()
                writer.writerows(records)
        (work / "summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf8"
        )
        work.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    audit(args.packet, args.out)
