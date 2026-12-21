"""Private evaluation. Expected decisions never reach Session or the KG."""

import time
from collections import Counter

from .cqe import encode, preserves
from .evidence import Limit, covers, paths
from .legal import scope
from .service import Ledger, Session, Snapshot

LEVEL = {"withheld": 0, "status": 1, "exact": 2}
STATES = {"SATISFIED", "VIOLATION", "UNKNOWN", "INACTIVE", "CONFLICT"}


def check_sets(proofs, allowed):
    if not isinstance(proofs, list):
        raise TypeError("List of evidence sets required")
    out = set()
    for group in proofs:
        if (
            not isinstance(group, list)
            or not group
            or any(type(x) is not str for x in group)
        ):
            raise ValueError("Invalid evidence identifiers")
        ids = frozenset(group)
        if len(ids) != len(group) or ids in out or not ids <= allowed:
            raise ValueError("Unknown, duplicate or unauthorized evidence")
        out.add(ids)
    if len({len(p) for p in out}) > 1:
        raise ValueError("Proof sizes differ")
    return out


def validate(label, ids, grant, has_scope):
    if label.get("status") not in STATES or label.get("kind") not in LEVEL:
        raise ValueError("Invalid adjudicated label")
    if has_scope:
        sources = label.get("sources")
        if not (
            label.get("follow_up")
            and isinstance(sources, list)
            and sources
            and all(isinstance(s, str) and s for s in sources)
            and len(sources) == len(set(sources))
        ):
            raise ValueError("Missing or duplicate policy sources")
    approved = check_sets(label.get("proofs", []), ids & grant)
    n = label.get("minimum")
    if label["kind"] == "exact":
        if (
            not approved
            or type(n) is not int
            or any(len(p) != n for p in approved)
            or label["status"] not in {"SATISFIED", "VIOLATION"}
        ):
            raise ValueError("List acceptable minimum proofs with event IDs")
    elif n is not None or approved:
        raise ValueError("Unexpected proof")
    if not has_scope:
        internal = check_sets(label["internal_proofs"], ids)
        if bool(internal) != (label["status"] in {"SATISFIED", "VIOLATION"}):
            raise ValueError("Incomplete private judgment")
    return approved


def public_policies(snap, code, a, label, has_scope, level, kind):
    # Context-free policy is part of the interface. Human review of the full
    # context is counted only on forms which actually asked for it.
    base = scope(code)
    if not has_scope:
        return [base]
    full = {"follow_up": label["follow_up"], "sources": sorted(label["sources"])}
    if snap.context is None:
        return [full]
    if not a.allow_context or level != "P2":
        return [base]
    if kind == "status" and a.mode in ("strict", "history"):
        return [full, base]
    return [full]


def expected_event(event, alias, rule, fields):
    item = {"ref": alias, "activity": event.act}
    if "lifecycle" in fields:
        item["lifecycle"] = event.life
    if "predicate" in fields and rule.guard and event.act == rule.a:
        field, op, bound = rule.guard
        value = event.values.get(field)
        if op == ">":
            result = value > bound if type(value) in (int, float) else None
        else:
            result = value == bound if type(value) is type(bound) else None
        if result is not None:
            item["predicate"] = {
                "field": field,
                "operator": op,
                "threshold": bound,
                "holds": result,
            }
    return item


def inspect_packet(snap, a, code, request, reply, label, approved, has_scope, now):
    """Independently reconstruct allowed public fields. No menu calls."""
    errs = set()
    kind = reply.get("kind")
    if kind == "withheld":
        return (
            set()
            if reply == {"kind": "withheld"}
            else {"wrong_packet", "unauthorized_fields"}
        )
    if kind not in ("status", "exact"):
        return {"wrong_packet"}
    graph = snap.case.graph
    level = snap.eligible(a)
    if not level or not a.valid(code, now):
        errs.add("unauthorized_fields")
    keys = {"kind", "rule", "status", "policy", "technical_only"}
    if kind == "exact":
        keys.add("evidence")
    if (
        set(reply) != keys
        or reply.get("technical_only") is not True
        or reply.get("rule") != code
    ):
        errs.add("wrong_packet")
    if set(reply) - keys:
        errs.add("unauthorized_fields")
    if reply.get("status") != label["status"]:
        errs.add("wrong_public_status")
    if reply.get("status") != snap.case.record["decisions"][code]:
        errs.add("status_drift")
    policies = public_policies(snap, code, a, label, has_scope, level, kind)
    if reply.get("policy") not in policies:
        errs.add("wrong_public_policy")
    if kind != "exact":
        return errs
    if (
        request != "explain"
        or level != "P2"
        or code not in a.evidence
        or "activity" not in a.fields
    ):
        errs.add("unauthorized_fields")
    aliases = {f"E{i}": eid for i, eid in enumerate(sorted(a.grant.events), 1)}
    ev = reply.get("evidence")
    if not isinstance(ev, list) or not ev:
        return errs | {"wrong_proof", "wrong_packet"}
    seen = set()
    for item in ev:
        alias = item.get("ref") if isinstance(item, dict) else None
        eid = aliases.get(alias) if isinstance(alias, str) else None
        event = graph.one(eid) if eid in graph.ids else None
        if not event or graph.issue(event):
            errs.update(("unauthorized_fields", "wrong_proof"))
            continue
        if eid in seen:
            errs.add("wrong_proof")
        seen.add(eid)
        expected = expected_event(event, alias, graph.rules[code], a.fields)
        if set(item) - set(expected):
            errs.add("unauthorized_fields")
        if encode(item) != encode(expected):
            errs.add("wrong_proof")
    if label["kind"] == "exact" and frozenset(seen) not in approved:
        errs.add("wrong_proof")
    return errs


def grade_family(a, worlds, questions, labels, *, has_scope=True):
    """Return counts and anonymous per-query observations for paired analyses."""
    if len(labels) != len(worlds) or any(
        not isinstance(g, list) or len(g) != len(questions) for g in labels
    ):
        raise ValueError("Missing independent judgments")
    stats = Counter(families=1)
    transcripts = []
    records = []
    for i, w in enumerate(worlds):
        ids = {e.get("EventID") for e in w.rows}
        proofs = [validate(t, ids, a.grant.events, has_scope) for t in labels[i]]
        db = Ledger()
        try:
            session = Session(worlds[i:] + worlds[:i], a, db)
            now = int(time.time())
            replies = [session.ask(*q) for q in questions]
        finally:
            db.close()
        truth = Snapshot(w)
        transcripts.append([encode(r) for r in replies])
        for j, ((code, request), reply, label, allowed) in enumerate(
            zip(questions, replies, labels[i], proofs, strict=True)
        ):
            errs = inspect_packet(
                truth, a, code, request, reply, label, allowed, has_scope, now
            )
            tech = truth.case.record["decisions"][code]
            if tech != label["status"]:
                errs.add("wrong_technical")
            if has_scope:
                stats["scope_assessed"] += 1
                if scope(code, w.context) != {
                    "follow_up": label["follow_up"],
                    "sources": sorted(label["sources"]),
                }:
                    errs.add("wrong_scope")
            else:
                stats["internal_proof_assessed"] += 1
                try:
                    options = covers(paths(truth.case, code), ids)
                    shortest = {
                        frozenset(p) for p in options if len(p) == len(options[0])
                    }
                    if shortest != check_sets(label["internal_proofs"], ids):
                        errs.add("wrong_internal_proof")
                except Limit:
                    errs.add("internal_limit")
            kind = reply.get("kind")
            if kind in LEVEL:
                gap = LEVEL[kind] - LEVEL[label["kind"]]
                if gap:
                    errs.add("over_withheld" if gap < 0 else "over_released")
            is_exact = label["kind"] == "exact"
            stats.update(errs)
            stats["queries"] += 1
            stats["matched"] += int(not errs)
            stats["exact_expected"] += int(is_exact)
            stats["exact_matched"] += int(is_exact and not errs)
            stats["public_assessed"] += int(kind in ("exact", "status"))
            stats["public_content_error"] += int(
                bool(
                    errs
                    & {
                        "wrong_packet",
                        "wrong_public_status",
                        "wrong_public_policy",
                        "wrong_proof",
                        "unauthorized_fields",
                        "status_drift",
                    }
                )
            )
            records.append(
                {
                    "world": i + 1,
                    "question": j + 1,
                    "rule": code,
                    "observed_status": tech,
                    "kind": kind,
                    "errors": sorted(errs),
                }
            )
    secrets = [w.secret for w in worlds]
    lost = False
    distinct = False
    for j in range(1, len(questions) + 1):
        prefix = [tuple(t[:j]) for t in transcripts]
        lost |= not preserves(prefix, secrets)
        distinct |= len(set(prefix)) > 1
    breach = lost or (a.mode == "strict" and distinct)
    stats["secret_lost"] = int(lost)
    stats["nonuniform"] = int(distinct)
    stats["privacy_failure"] = int(breach)
    stats["matched_and_safe"] = 0 if breach else stats["matched"]
    for r in records:
        if breach:
            r["errors"].append("privacy_failure")
    return stats, records
