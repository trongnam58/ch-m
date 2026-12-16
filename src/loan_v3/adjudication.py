"""Apply independently attested event-to-offer links to a derived technical view only."""

import json
from pathlib import Path

from src.loan_v3 import queue
from src.loan_v3.common import (
    check_sha,
    digest,
    dump,
    fresh,
    lines,
    seal,
    verify,
    write_rows,
)
from src.loan_v3.reasoning import (
    ACCEPT,
    clean,
    minimal_requests,
    review_signals,
    timestamp,
)


def resolution(case, forms, root):
    events = case["events"]
    originals = {r["trigger"]: r for r in review_signals(events)}
    by_node = {e["event_node"]: e for e in events}
    used = set()
    transactions = {}
    if len(by_node) != len(events):
        raise ValueError("Non-unique event nodes")
    amendments = []
    for link in forms:
        node = link["event_node"]
        offer = link["offer_id"]
        before = originals.get(node)
        if (
            node in used
            or not before
            or link["case_id"] != case["case_id"]
            or not clean(offer)
            or "identity" not in before["gaps"]
            or not all(
                isinstance(link.get(k), str) and link[k].strip()
                for k in (
                    "reviewer",
                    "basis",
                    "transaction_id",
                    "reviewed_at",
                    "offer_id",
                )
            )
        ):
            raise ValueError(
                "Unresolved identity and a complete independent review required"
            )
        used.add(node)
        transaction = link["transaction_id"].strip()
        if transactions.setdefault(transaction, offer) != offer:
            raise ValueError(
                "One transaction cannot confirm two owners in the same application"
            )
        event = by_node[node]
        if (
            event["activity"] != ACCEPT
            or not clean(event["event_id"])
            or clean(event["offer_id"])
            or event["event_id"] != link["event_id"]
            or event["time"] != link["time"]
            or offer not in before["candidates"]
        ):
            raise ValueError("Cannot override an owner or bind an unknown candidate")
        at = timestamp(link["reviewed_at"])
        if at is None or at < timestamp(event["time"]):
            raise ValueError("Invalid review time")
        roles = []
        fingerprints = []
        for proof in link["documents"]:
            location = (root / proof["file"]).resolve()
            if (
                not location.is_relative_to(root.resolve())
                or location.stat().st_size == 0
            ):
                raise ValueError(
                    "Document must be inside the review packet and nonempty"
                )
            check_sha(location, proof["sha256"])
            if any(
                proof[k] != link[k] for k in ("case_id", "offer_id", "transaction_id")
            ):
                raise ValueError("Evidence scope differs")
            roles.append(proof["role"])
            fingerprints.append(proof["sha256"])
        if sorted(roles) not in minimal_requests(["identity"]) or len(
            set(fingerprints)
        ) != len(roles):
            raise ValueError("Inadequate identity evidence")
        amendments.append(
            {"case_id": case["case_id"], "review": link, "before": before}
        )
    # Evaluate each attestation separately. A later review must not silently
    # complete other missing links on the same application.
    for item in amendments:
        link = item["review"]
        changed = [
            dict(e, offer_id=link["offer_id"])
            if e["event_node"] == link["event_node"]
            else e
            for e in events
        ]
        item["after"] = next(
            r for r in review_signals(changed) if r["trigger"] == link["event_node"]
        )
    return amendments


def run(args):
    q = args.queue
    if q.name != "queue.jsonl":
        raise ValueError("Expected a sealed queue")
    verify(q.parent, "queue", queue.OUTPUTS)
    if args.out.resolve().is_relative_to(q.parent.resolve()):
        raise ValueError("Keep review outside the sealed queue")
    source = digest(q)
    submitted = digest(args.links)
    forms = {}
    for line in lines(args.links):
        if line["queue_sha256"] != source:
            raise ValueError("Different review cohort")
        forms.setdefault(line["case_id"], []).append(line)
    if not forms:
        raise ValueError("Empty review")
    changes = []
    with q.open(encoding="utf8") as f:
        for line in f:
            case = json.loads(line)
            if match := forms.pop(case["case_id"], None):
                changes.extend(resolution(case, match, args.links.parent))
    if forms or digest(q) != source or digest(args.links) != submitted:
        raise ValueError("Unmatched case or changed inputs")
    with fresh(args.out) as out:
        write_rows(out / "technical_rechecks.jsonl", changes)
        dump(
            out / "summary.json",
            {
                "links": len(changes),
                "legal_decisions_added": 0,
                "basis": "Reviewer attestation and file hashes. Document content and reviewer independence require human verification.",
            },
        )
        seal(out, "technical-recheck", queue_sha256=source, submitted_sha256=submitted)
    print(f"Rechecked {len(changes)} technical links")


def register(subs):
    p = subs.add_parser(
        "recheck", help="Recheck a missing link after independent review"
    )
    for name in ("queue", "links", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.set_defaults(handler=run)
