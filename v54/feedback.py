"""Replay independently pinned evidence on private copies of dev case/rule pairs."""

import json
import re
from collections import defaultdict
from pathlib import Path

from src.loan_v3 import common as c
from v5.evidence import no_duplicates
from v5.graph import (
    ACT,
    CASE,
    DEV_SHA,
    LIFE,
    ONLINE,
    SENT,
    TIME,
    Graph,
    check_link,
    encode,
    identifier,
    key,
    sha,
)
from v5.symbolic import close_in_time
from v40.provenance import trace
from v52 import release
from v52.controls import UNK, YES, visible
from v52.publication import publish, unused
from v53.policy import assess

from .routing import route

DISPATCH = {"R05", "R07", "R09", "R15", "R16"}
ADDRESS = {"case_key", "view_key", "rule", "proof_digest", "source", "anchor", "event"}
AMOUNT = "case:RequestedAmount"


def _require(condition, problem):
    if not condition:
        raise ValueError(problem)


def _schema(value, fields):
    _require(isinstance(value, dict) and set(value) == fields, "Wrong evidence schema")


def _token(value):
    _require(identifier(value) and identifier(value) == value, "Invalid evidence ID")
    return value


def _parse(raw):
    data = json.loads(raw, object_pairs_hook=no_duplicates)
    encode(data)  # Reject NaN and infinity, including overflow in JSON numbers.
    return data


def _read(path):
    _require(
        path.suffix.lower() == ".json" and path.is_file() and not path.is_symlink(),
        "Expected a regular local JSON file",
    )
    return path.read_bytes()


def _intake(raw, digest, reply):
    _require(sha(raw) == digest, "Independent register hash mismatch")
    body, selection = _parse(raw), _parse(reply)
    _schema(body, {"source_sha256", "issuer", "facts"})
    _schema(selection, {"register_sha256", "reviewer", "documents"})
    issuer, reviewer = _token(body["issuer"]), _token(selection["reviewer"])
    _require(issuer.casefold() != reviewer.casefold(), "Reviewer cannot be issuer")
    _require(body["source_sha256"] == DEV_SHA, "Register belongs to another export")
    _require(selection["register_sha256"] == digest, "Stale reply")
    facts, documents = body["facts"], selection["documents"]
    _require(isinstance(facts, list) and facts, "Missing evidence")
    _require(isinstance(documents, list) and documents, "Missing document references")
    groups = defaultdict(list)
    registered, addresses = set(), set()
    for fact in facts:
        _schema(fact, ADDRESS | {"document", "witness"})
        for field in ADDRESS - {"anchor"}:
            _token(fact[field])
        _require(type(fact["anchor"]) is int and fact["anchor"] > 0, "Invalid anchor")
        doc = _token(fact["document"])
        pair = fact["case_key"], fact["rule"]
        address = pair + (fact["event"],)
        _require(
            doc not in registered and address not in addresses, "Duplicate evidence"
        )
        registered.add(doc)
        addresses.add(address)
        groups[pair].append(fact)
    # The reviewer can neither supply facts nor silently omit contrary documents.
    _require(
        len(documents) == len(registered)
        and {_token(doc) for doc in documents} == registered,
        "Reply must enumerate the bound documents exactly once",
    )
    return groups, key(issuer), key(reviewer)


def _bind(rows, cid, pair, facts):
    """Check both the exported queue and a fresh symbolic replay of its source."""
    code = facts[0]["rule"]
    _require(code in DISPATCH | {"R12", "R20"}, "Unsupported rule")
    before = assess(rows)
    _, work, flagged = route(rows)
    expected = {
        "case_key": c.key(cid),
        "view_key": c.key(cid, trace(rows)),
        "proof_digest": key(before["details"]),
        "rule": code,
    }
    _require(
        pair
        and pair["state"] == before["decisions"][code] == UNK
        and pair["trace_flag"] is True
        and code in work
        and code in flagged,
        "No matching open trace request",
    )
    for fact in facts:
        _require(
            all(pair.get(k) == fact[k] == v for k, v in expected.items()),
            "Stale case, rule, view or proof",
        )
        for tasks in (pair["tasks"], work[code]["tasks"]):
            _require(
                any(
                    all(task.get(k) == fact[k] for k in ("source", "anchor", "event"))
                    for task in tasks
                ),
                "No such source and activation",
            )
    return expected


def _prepare(g, fact, event_ids):
    """Return the supplement, or an audit-only comparison against a recorded fact."""
    code, witness = fact["rule"], fact["witness"]
    a = next(e for e in g.events if e.uid == fact["event"])
    fields = {CASE, "EventID"}
    if code == "R20":
        fields.add(AMOUNT)
    else:
        fields.update({TIME, ACT, LIFE})
        if code in DISPATCH:
            fields.add("OfferID")
    _schema(witness, fields)
    _require(witness[CASE] == g.case, "Cross-case evidence")
    eid = _token(witness["EventID"])
    if code == "R20":
        _require(eid == a.eid and g.one(eid) is a, "Wrong application event")
        _require(type(witness[AMOUNT]) in (int, float), "Invalid requested amount")
        matched = witness[AMOUNT] == a.values.get(AMOUNT)
        return None, "amount_matches" if matched else "amount_disagrees"

    _require(eid not in event_ids, "Event ID already present")
    event_ids.add(eid)
    rule = g.rules[code]
    reverse = rule.template.endswith("Precedence")
    _require(
        witness[ACT] == (rule.a if reverse else rule.b) and witness[LIFE] == "complete",
        "Wrong activity, channel or lifecycle",
    )
    _require(
        re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|[+-]\d\d:\d\d)",
            _token(witness[TIME]),
        ),
        "Expected timestamp with offset",
    )
    b = Graph.build([witness], g.source).one(eid)
    left, right = (b, a) if reverse else (a, b)
    _require(
        a.time is not None and b.time is not None and close_in_time(left, right, rule),
        "Wrong order or deadline",
    )
    if code in DISPATCH:
        owner = _token(witness["OfferID"])
        _require(g.origin(owner) and (code == "R15" or a.owner == owner), "Wrong offer")
        # A competing dispatch can never replace the existing channel or timestamp.
        if any(e.act in (SENT, ONLINE) for e in g.offers[owner]):
            return None, "dispatch_needs_reconciliation"
    return witness, "supplement"


def _replay(rows, facts, event_ids):
    g = Graph.build(visible(rows), key("blind-view"))
    documents, additions = [], []
    for fact in facts:
        witness, outcome = _prepare(g, fact, event_ids)
        receipt = {
            "source": fact["source"],
            "anchor": fact["anchor"],
            "event": fact["event"],
            "document_id_sha256": key(fact["document"]),
            "fact_sha256": key(fact),
            "outcome": outcome,
            "supplemental_event_uid": None,
            "cited_for_bound_anchor": False,
        }
        if witness:
            additions.append(witness)
        documents.append(receipt)
    revised = [*rows, *additions]
    graph = Graph.build(visible(revised), g.source)
    after = assess(revised)
    code = facts[0]["rule"]
    detail = after["details"][code]
    for fact, receipt in zip(facts, documents, strict=True):
        if receipt["outcome"] != "supplement":
            continue
        b = graph.one(fact["witness"]["EventID"])
        if b.act == SENT:
            _require(
                not check_link(graph, b, b.owner, confirm=True), "Invalid offer path"
            )
        # A single earlier call can be the chosen witness for multiple validations.
        receipt["supplemental_event_uid"] = b.uid
        receipt["cited_for_bound_anchor"] = any(
            receipt["event"] in path and b.uid in path for path in detail["citations"]
        )
    if after["decisions"][code] == YES:
        _require(
            any(doc["cited_for_bound_anchor"] for doc in documents),
            "No cited supplemental evidence",
        )
    return {
        "documents": documents,
        "before": UNK,
        "after": after["decisions"][code],
        "after_proof_digest": key(after["details"]),
        "detail": detail,
        "legal_verdict": None,
    }


def run(
    dev_dir: Path, output: Path, register: Path, digest: str, reply: Path, pin: str
):
    """The CLI checks the source lock and sealed dev run before this entry point."""
    unused(output)
    _require(
        not output.resolve().is_relative_to(dev_dir.resolve()), "Read-only dev run"
    )
    raw_reply = _read(reply)
    groups, issuer, reviewer = _intake(_read(register), digest.lower(), raw_reply)
    manifest = _parse(_read(dev_dir / "manifest.json"))
    queue_path = dev_dir / "queue.jsonl"
    _require(
        manifest.get("split") == "dev" and not queue_path.is_symlink(),
        "Expected a local dev queue",
    )
    raw_queue = queue_path.read_bytes()
    _require(
        sha(raw_queue) == manifest["files"]["queue.jsonl"],
        "Queue changed since publication",
    )
    queue = {}
    for line in raw_queue.splitlines():
        item = _parse(line)
        pair = item["case_key"], item["rule"]
        _require(pair not in queue, "Duplicate queue entry")
        queue[pair] = item
    logs, meta = release.load("dev", False)
    _require(
        meta["source"] == DEV_SHA and meta["split"] == "dev", "Expected dev source"
    )
    cases = {c.key(cid): cid for cid in logs}
    event_ids = {
        identifier(row.get("EventID")) for rows in logs.values() for row in rows
    }
    audit = []
    for pair, facts in sorted(groups.items()):
        cid = cases.get(pair[0])
        _require(cid is not None, "Unknown case")
        rows = logs[cid]
        bound = _bind(rows, cid, queue.get(pair), facts)
        # One isolated branch per submitted pair. Never propagate a group decision.
        audit.append(bound | _replay(rows, facts, event_ids))
    payload = "".join(encode(item) + "\n" for item in audit).encode()
    verified = sum(a["after"] == YES for a in audit)
    summary = {
        "split": "dev",
        "source_sha256": DEV_SHA,
        "lock_sha256": pin,
        "queue_sha256": sha(raw_queue),
        "register_sha256": digest.lower(),
        "reply_sha256": sha(raw_reply),
        "issuer_sha256": issuer,
        "reviewer_sha256": reviewer,
        "audit_sha256": sha(payload),
        "submitted_pairs": len(audit),
        "verification_scope": "conditional_symbolic_replay",
        "issuer_authentication": "outside_workflow",
        "verified_pairs": verified,
        "remaining_submitted_pairs": len(audit) - verified,
        "legal_verdict": None,
    }
    with publish(output) as stage:
        (stage / "audit.jsonl").write_bytes(payload)
        (stage / "summary.json").write_bytes((encode(summary) + "\n").encode())
    return summary
