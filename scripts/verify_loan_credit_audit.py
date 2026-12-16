"""Replay the two credit-score screens against raw packet rows without querying the KG."""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def score_value(value):
    if value is None:
        return None
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else str(value)
    except (ValueError, TypeError):
        return str(value)


def verify_case(case_id, case, application, accepted_rows, totals):
    expected_rows, observed_rows = Counter(), Counter()
    rows = case["events"]
    created = []
    expected_pending, expected_unlinked = Counter(), Counter()
    linked_offers = set()
    known = set(case["offers"])
    counts = Counter(e["EventID"] for e in rows if e["EventID"] is not None)
    occurrence = Counter()
    source_nodes = {}
    for ordinal, e in enumerate(rows):
        eid = e["EventID"]
        occurrence[eid] += 1
        node = f"event:{eid}"
        if eid is None:
            node = f"event-row:{ordinal}"
        elif counts[eid] > 1:
            node = f"event-occurrence:{occurrence[eid]}:{eid}"
        source_nodes[node] = e
        if str(e["lifecycle:transition"]).lower() != "complete":
            continue
        raw, eid, time = e["OfferID"], e["EventID"], pd.Timestamp(e["time:timestamp"])
        if e["concept:name"] == "O_Create Offer":
            owner = raw if raw in known else eid if not raw and eid in known else None
            if raw in known and eid in known and raw != eid:
                owner = None
            created.append((eid, time, raw, owner, score_value(e.get("CreditScore"))))
        if e["concept:name"] == "A_Pending":
            expected_pending[eid, time] += 1
        if e["concept:name"] == "O_Accepted":
            if raw in known:
                expected_rows[case_id, raw, eid, time] += 1
                linked_offers.add(raw)
            else:
                expected_unlinked[eid, time] += 1
    for offer in known - linked_offers:
        expected_rows[case_id, offer, None, None] += 1

    def verify_node(ref, activity):
        raw = source_nodes.get(ref["event_node"])
        if (
            raw is None
            or raw["concept:name"] != activity
            or raw["EventID"] != ref["event_id"]
            or raw["lifecycle:transition"].lower() != "complete"
            or str(pd.Timestamp(raw["time:timestamp"]))
            != str(pd.Timestamp(ref["timestamp"]))
        ):
            raise ValueError(f"Unknown or inconsistent event citation in {case_id}")
        return raw

    def check_witnesses(screen, stamp, owner=None):
        eligible = [c for c in created if owner is None or c[3] == owner]
        before = [c for c in eligible if c[1] < stamp]
        unresolved = [
            c for c in eligible if pd.isna(c[1]) or pd.isna(stamp) or c[1] == stamp
        ]
        for key, wanted in (
            ("earlier_creations", before),
            ("order_unresolved", unresolved),
        ):
            for w in screen[key]:
                raw = verify_node(w, "O_Create Offer")
                if raw["OfferID"] != w["raw_offer_id"] or score_value(
                    raw.get("CreditScore")
                ) != score_value(w["raw_credit_score"]):
                    raise ValueError(
                        "Cited creation row differs from reported attributes"
                    )
            found = [
                (
                    w["event_id"],
                    pd.Timestamp(w["timestamp"]),
                    w["raw_offer_id"],
                    w["offer_id"],
                    score_value(w["raw_credit_score"]),
                )
                for w in screen[key]
            ]
            if Counter(found) != Counter(wanted):
                raise ValueError(
                    f"Source witness mismatch for {case_id}, {owner}, {key}"
                )
            totals["witness_references_checked"] += len(found)
        classes = {
            "positive"
            if isinstance(c[4], float) and 0 < c[4] < float("inf")
            else "zero"
            if c[4] == 0
            else "unknown"
            for c in before
        }
        if owner is not None and len(classes) > 1:
            pattern = "other_or_unresolved_score"
        elif "positive" in classes:
            pattern = "positive_recorded"
        elif unresolved:
            pattern = "order_unresolved"
        elif not before:
            pattern = "no_earlier_creation"
        elif all(c[4] == 0 for c in before):
            pattern = "only_zero_recorded"
        else:
            pattern = "other_or_unresolved_score"
        if screen["pattern"] != pattern:
            raise ValueError(f"Screen pattern mismatch for {case_id}, {owner}")

    pending = json.loads(application["pending_evidence"])

    def identity(ref):
        return ref["event_id"], pd.Timestamp(ref["timestamp"])

    if Counter(identity(h["trigger"]) for h in pending) != expected_pending:
        raise ValueError("Pending trigger mismatch")
    unlinked = json.loads(application["unlinked_acceptances"])
    if Counter(identity(h) for h in unlinked) != expected_unlinked:
        raise ValueError("Unlinked acceptance mismatch")
    for trigger in unlinked:
        if verify_node(trigger, "O_Accepted")["OfferID"] != trigger["offer_id"]:
            raise ValueError("Unlinked acceptance citation mismatch")
    for hit in pending:
        verify_node(hit["trigger"], "A_Pending")
        check_witnesses(hit, identity(hit["trigger"])[1])
    for row in accepted_rows:
        offer = row["offer_id"]
        if not row["witnesses"]:
            observed_rows[case_id, offer, None, None] += 1
            continue
        hit = json.loads(row["witnesses"])
        if verify_node(hit["trigger"], "O_Accepted")["OfferID"] != offer:
            raise ValueError("Cited acceptance belongs to another offer")
        eid, time = identity(hit["trigger"])
        if (
            hit["trigger"]["offer_id"] != offer
            or pd.Timestamp(row["accepted_at"]) != time
        ):
            raise ValueError("Acceptance attributed to a different offer or time")
        observed_rows[case_id, offer, eid, time] += 1
        for screen, column, owner in (
            ("offer_screen", "offer_pattern", offer),
            ("application_screen", "case_pattern", None),
        ):
            check_witnesses(hit[screen], time, owner)
            if row[column] != hit[screen]["pattern"]:
                raise ValueError(
                    "Displayed pattern differs from its supporting evidence"
                )
        totals["acceptance_events_checked"] += 1
        positives = [
            c for c in created if c[1] < time and isinstance(c[4], float) and c[4] > 0
        ]
        other_only = bool(positives) and all(
            c[3] is not None and c[3] != offer for c in positives
        )
        if (
            hit["positive_witnesses_only_on_other_offers"] != other_only
            or row["positive_only_on_other_offers"].lower() != str(other_only).lower()
        ):
            raise ValueError("Cross-offer comparison differs from source rows")
    if observed_rows != expected_rows:
        raise ValueError(
            f"Acceptance events or offer coverage differ from raw evidence: {case_id}"
        )


def verify(packet, audit):
    protocol = json.loads((packet / "protocol.json").read_text(encoding="utf8"))
    raw_path = packet / "evidence.jsonl"
    summary = json.loads((audit / "summary.json").read_text(encoding="utf8"))
    with raw_path.open("rb") as raw:
        checksum = hashlib.file_digest(raw, "sha256").hexdigest()
    if (
        checksum != protocol["evidence_sha256"]
        or checksum != summary["evidence_sha256"]
    ):
        raise ValueError("Pilot evidence fingerprint mismatch")
    accepted_rows = read_rows(audit / "credit_screening.csv")
    app_rows = read_rows(audit / "application_screening.csv")
    cases = {
        case["case_id"]: case
        for case in map(json.loads, raw_path.read_text(encoding="utf8").splitlines())
    }
    apps = {r["case_id"]: r for r in app_rows}
    if (
        cases.keys() != apps.keys()
        or len(apps) != len(app_rows)
        or sorted(cases) != sorted(protocol["selected_case_ids"])
    ):
        raise ValueError("Application coverage mismatch")
    by_case = defaultdict(list)
    for row in accepted_rows:
        if row["case_id"] not in cases:
            raise ValueError("Unknown application in review output")
        by_case[row["case_id"]].append(row)
    totals = Counter()
    for case_id, case in cases.items():
        verify_case(case_id, case, apps[case_id], by_case[case_id], totals)
    return {"evidence_sha256": checksum, "applications_checked": len(cases), **totals}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.packet, args.audit), indent=2))
