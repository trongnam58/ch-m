"""Scoped replay of a pinned dev register, with one independent branch per pair."""

from collections import defaultdict
from pathlib import Path

from src.loan_v3 import common as c
from v5.graph import (
    ACCEPT,
    ACT,
    CASE,
    CREATE,
    DEV_SHA,
    SENT,
    Graph,
    check_link,
    encode,
    identifier,
    key,
    sha,
)
from v40.provenance import trace
from v52 import release
from v52.controls import NO, UNK, YES, visible
from v52.publication import publish, unused
from v54.feedback import (
    ADDRESS,
    DISPATCH,
    _parse,
    _prepare,
    _read,
    _require,
    _schema,
    _token,
)

from . import policy

LOCATION = ADDRESS - {"source"}
SOURCES = {
    "application": {"R20"},
    "call_log": {"R12"},
    "dispatch": DISPATCH,
    "link_register": policy.BRIDGED,
    "credit_register": {"R17"},
    "coverage": policy.CERTIFIABLE,
}


def _expand(entry):
    """One document may name several explicit tasks, including across controls."""
    if isinstance(entry, dict) and "addresses" in entry:
        _schema(entry, {"document", "source", "witness", "addresses"})
        addresses = entry["addresses"]
        _require(isinstance(addresses, list) and addresses, "No addresses")
        base = {k: v for k, v in entry.items() if k != "addresses"}
        for address in addresses:
            _schema(address, LOCATION)
            yield base | address
    else:
        _schema(entry, ADDRESS | {"document", "witness"})
        yield entry


def _intake(raw, digest, response, *, source_sha256=DEV_SHA):
    _require(sha(raw) == digest, "Independent register hash mismatch")
    body, reply = _parse(raw), _parse(response)
    _schema(body, {"source_sha256", "issuer", "facts"})
    _schema(reply, {"register_sha256", "reviewer", "documents"})
    _require(body["source_sha256"] == source_sha256, "Wrong source snapshot")
    _require(reply["register_sha256"] == digest, "Stale reply")
    issuer, reviewer = _token(body["issuer"]), _token(reply["reviewer"])
    _require(issuer.casefold() != reviewer.casefold(), "Reviewer cannot be issuer")
    facts, docs = body["facts"], reply["documents"]
    _require(isinstance(facts, list) and facts, "Missing evidence")
    _require(isinstance(docs, list) and docs, "Missing document references")
    groups, documents, events, addresses = defaultdict(list), {}, {}, set()
    for entry in facts:
        for fact in _expand(entry):
            for field in ADDRESS - {"anchor"}:
                _token(fact[field])
            anchor = fact["anchor"]
            _require(type(anchor) is int and anchor > 0, "Invalid anchor")
            source, code = fact["source"], fact["rule"]
            _require(code in SOURCES.get(source, ()), "Unexpected source or rule")
            case, doc = fact["case_key"], _token(fact["document"])
            witness = fact["witness"]
            _require(isinstance(witness, dict), "Expected a source record")
            stamp = key(case, source, witness)
            _require(documents.setdefault(doc, stamp) == stamp, "Conflicting document")
            if source != "coverage":
                eid = _token(witness.get("EventID"))
                _require(events.setdefault(eid, stamp) == stamp, "Conflicting event ID")
            address = (case, code, source, fact["event"])
            _require(address not in addresses, "Duplicate task")
            addresses.add(address)
            groups[case, code].append(fact)
    _require(
        len(docs) == len(documents) and {_token(d) for d in docs} == documents.keys(),
        "Reply must list each registered document exactly once",
    )
    return groups, key(issuer), key(reviewer)


def _bind(cid, rows, before, item, facts):
    code = facts[0]["rule"]
    expected = {
        "case_key": c.key(cid),
        "view_key": c.key(cid, trace(rows)),
        "proof_digest": key(before["details"]),
        "rule": code,
    }
    fresh = before["pending"].get(code)
    _require(
        item and fresh and item["state"] == before["decisions"][code] == UNK,
        "No matching open request",
    )
    for fact in facts:
        _require(
            all(item.get(k) == fact[k] == v for k, v in expected.items()),
            "Stale case, view, rule or proof",
        )
        for tasks in (item["tasks"], fresh["tasks"]):
            _require(
                any(
                    all(t.get(k) == fact[k] for k in ("event", "anchor", "source"))
                    for t in tasks
                ),
                "Wrong task or activation",
            )
    return expected


def _verify(g, fact, recorded):
    source, w = fact["source"], fact["witness"]
    _require(w.get(CASE) == g.case, "Cross-case evidence")
    a = next((e for e in g.events if e.uid == fact["event"]), None)
    _require(a and a.pos + 1 == fact["anchor"], "Wrong anchor")
    if source == "coverage":
        _schema(w, {CASE, "scope", "complete", "view_key", "rule"})
        _require(
            w["scope"] == "complete_case"
            and w["complete"] is True
            and w["view_key"] == fact["view_key"]
            and w["rule"] == fact["rule"],
            "Wrong coverage scope",
        )
        return "coverage"
    if source == "link_register":
        _schema(w, {CASE, "EventID", "OfferID"})
        owner = _token(w["OfferID"])
        _require(
            a.act == ACCEPT
            and a.eid == w["EventID"]
            and a.owner == owner
            and not check_link(g, a, owner, confirm=True),
            "Invalid acceptance link",
        )
        return "corroborated_link"
    if source == "credit_register":
        _schema(w, {CASE, "EventID", "CreditScore"})
        _require(
            a.act == CREATE
            and a.eid == w["EventID"]
            and g.one(a.eid) is a
            and type(w["CreditScore"]) in (int, float),
            "Wrong credit record",
        )
        matched = w["CreditScore"] == a.values.get("CreditScore")
        return "credit_matches" if matched else "credit_disagrees"
    # v5.4 validates the exact BPIC schema, activity, lifecycle, chronology,
    # deadline and owner. Cross-address reuse is checked by _intake instead.
    if source != "application":
        _require(w["EventID"] not in recorded, "Event ID already recorded")
    _, outcome = _prepare(g, fact, set())
    return outcome


def _validate_timeline(rows, additions, contacts):
    """Check jointly supplied records for contradictions without sharing decisions."""
    if not additions:
        return
    graph = Graph.build(visible([*rows, *additions.values()]), key("blind-view"))
    for eid, witness in additions.items():
        if witness[ACT] == SENT:
            _require(policy.valid_dispatch(graph, graph.one(eid)), "Invalid dispatch")
    index = {e.uid: e for e in graph.events}
    for fact in contacts:
        floor = policy.call_floor(graph, index[fact["event"]])
        call = graph.one(fact["witness"]["EventID"])
        _require(floor is not None and floor < call.time, "Call before reliable origin")


def _replay(rows, bound, entries):
    code = bound["rule"]
    additions, links, certified = {}, {}, set()
    receipts = []
    for fact, outcome in entries:
        witness = fact["witness"]
        if outcome == "coverage":
            certified.add(code)
        elif outcome == "corroborated_link":
            links[witness["EventID"]] = witness["OfferID"]
        elif outcome == "supplement":
            additions[witness["EventID"]] = witness
        receipts.append(
            {
                "source": fact["source"],
                "event": fact["event"],
                "anchor": fact["anchor"],
                "outcome": outcome,
                "document_id_sha256": key(fact["document"]),
                "witness_sha256": key(fact["source"], witness),
                "fact_sha256": key(fact),
            }
        )
    revised = [*rows, *additions.values()]
    after = policy.assess(revised, certified=certified, links=links)
    detail = after["details"][code]
    paths = detail["citations"]
    graph = Graph.build(visible(revised), key("blind-view"))
    for (fact, outcome), receipt in zip(entries, receipts, strict=True):
        if outcome == "supplement":
            event = graph.one(fact["witness"]["EventID"])
            receipt["supplemental_event_uid"] = event.uid
            receipt["cited_for_bound_anchor"] = any(
                receipt["event"] in path and event.uid in path for path in paths
            )
        elif outcome == "corroborated_link":
            origin = graph.origin(fact["witness"]["OfferID"])
            receipt["cited_for_bound_anchor"] = any(
                receipt["event"] in path and origin.uid in path for path in paths
            )
    decision = after["decisions"][code]
    if decision in (YES, NO):
        _require(
            certified or any(d.get("cited_for_bound_anchor") for d in receipts),
            "No scoped evidence for changed decision",
        )
    return bound | {
        "documents": receipts,
        "before": UNK,
        "after": decision,
        "after_proof_digest": key(after["details"]),
        "coverage_certified": code in certified,
        "links_confirmed": len(links),
        "supplemental_events": len(additions),
        "detail": detail,
        "legal_verdict": None,
    }


def _case(rows, cid, pairs, queue, recorded):
    g = Graph.build(visible(rows), key("blind-view"))
    before = policy.assess(rows)
    additions, contacts, branches = {}, [], []
    coverage = False
    for pair, facts in sorted(pairs.items()):
        bound = _bind(cid, rows, before, queue.get(pair), facts)
        entries = []
        for fact in facts:
            outcome = _verify(g, fact, recorded)
            entries.append((fact, outcome))
            if outcome == "coverage":
                coverage = True
            if outcome == "supplement":
                witness = fact["witness"]
                additions[witness["EventID"]] = witness
                if fact["source"] == "call_log":
                    contacts.append(fact)
        branches.append((bound, entries))
    _require(not (coverage and additions), "Contradictory coverage and new events")
    _validate_timeline(rows, additions, contacts)
    return [_replay(rows, bound, entries) for bound, entries in branches]


def _queue(dev_dir):
    manifest = _parse(_read(dev_dir / "manifest.json"))
    path = dev_dir / "queue.jsonl"
    _require(
        manifest.get("split") == "dev" and not path.is_symlink() and path.is_file(),
        "Expected dev queue",
    )
    raw = path.read_bytes()
    _require(sha(raw) == manifest["files"]["queue.jsonl"], "Queue changed")
    queue = {}
    for line in raw.splitlines():
        item = _parse(line)
        pair = item["case_key"], item["rule"]
        _require(pair not in queue, "Duplicate pair")
        queue[pair] = item
    return queue, sha(raw)


def run(
    dev_dir: Path, output: Path, register: Path, digest: str, reply: Path, pin: str
):
    """The CLI verifies the release pin and dev artifacts before calling run."""
    unused(output)
    _require(
        not output.resolve().is_relative_to(dev_dir.resolve()), "Read-only dev run"
    )
    response = _read(reply)
    groups, issuer, reviewer = _intake(_read(register), digest.lower(), response)
    queue, queue_digest = _queue(dev_dir)
    logs, meta = release.load("dev", False)
    _require(meta["split"] == "dev" and meta["source"] == DEV_SHA, "Wrong dev input")
    cases = {c.key(cid): cid for cid in logs}
    recorded = {identifier(r.get("EventID")) for rows in logs.values() for r in rows}
    jobs = defaultdict(dict)
    for pair, facts in groups.items():
        _require(pair[0] in cases, "Unknown dev case")
        jobs[cases[pair[0]]][pair] = facts
    audit = []
    for cid, pairs in sorted(jobs.items()):
        audit.extend(_case(logs[cid], cid, pairs, queue, recorded))
    payload = "".join(encode(item) + "\n" for item in audit).encode()
    satisfied = sum(a["after"] == YES for a in audit)
    violations = sum(a["after"] == NO for a in audit)
    documents = [d for a in audit for d in a["documents"]]
    summary = {
        "split": "dev",
        "source_sha256": DEV_SHA,
        "lock_sha256": pin,
        "queue_sha256": queue_digest,
        "register_sha256": digest.lower(),
        "reply_sha256": sha(response),
        "issuer_sha256": issuer,
        "reviewer_sha256": reviewer,
        "audit_sha256": sha(payload),
        "verification_scope": "conditional_symbolic_replay",
        "issuer_authentication": "outside_workflow",
        "submitted_documents": len({d["document_id_sha256"] for d in documents}),
        "bound_addresses": len(documents),
        "submitted_pairs": len(audit),
        "satisfied_pairs": satisfied,
        "violation_pairs": violations,
        "verified_pairs": satisfied + violations,
        "resolution_rate": (satisfied + violations) / len(audit),
        "unique_documents_per_pair": len({d["document_id_sha256"] for d in documents})
        / len(audit),
        "reused_addresses": len(documents)
        - len({d["document_id_sha256"] for d in documents}),
        "remaining_submitted_pairs": len(audit) - satisfied - violations,
        "legal_verdict": None,
    }
    with publish(output) as stage:
        (stage / "audit.jsonl").write_bytes(payload)
        (stage / "summary.json").write_bytes((encode(summary) + "\n").encode())
    return summary
