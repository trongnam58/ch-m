"""Technical signals with a separate, time-bounded evidence graph per acceptance."""

import re
from collections import defaultdict
from decimal import Decimal

from src.loan_v3.reasoning import (
    ACCEPT,
    CREATE,
    EvidenceGraph,
    clean,
    minimal_requests,
    timestamp,
)


def identifier(raw):
    """Source IDs are opaque text. Do not coerce arbitrary values into keys."""
    return clean(raw) if isinstance(raw, str) and raw.isprintable() else None


def score_text(value):
    """Canonical, nonnegative decimal text, without a float or rounding context."""
    text = clean(value)
    if text is None or not re.fullmatch(
        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", text
    ):
        return None
    n = Decimal(text)
    if n < 0:
        return None
    if not n:
        return "0"
    plain = format(n, "f")
    return plain.rstrip("0").rstrip(".") if "." in plain else plain


def normalize(event):
    row = dict(event)
    for key in ("event_id", "offer_id"):
        row[key] = identifier(row.get(key))
    row["time"] = clean(row.get("time"))
    row["lifecycle"] = (clean(row.get("lifecycle")) or "").lower()
    row["score"] = score_text(row.get("score"))
    return row


def is_anchor(e):
    # A missing lifecycle must be flagged for review. It cannot prove completion.
    return e["activity"] == ACCEPT and e["lifecycle"] in ("", "complete")


def next_requests(gaps):
    gaps = set(gaps)
    for priority in (
        "conflicting_owner",
        "identity",
        "trigger",
        "lifecycle",
        "creation",
        "conflicting_score",
    ):
        if priority in gaps:
            return minimal_requests([priority])
    return minimal_requests(gaps)


def _record(e):
    return e.get("source"), e.get("version"), e.get("event_id")


def _graph(events):
    versions = defaultdict(list)
    scopes = defaultdict(set)
    known = {e["offer_id"] for e in events if e["activity"].startswith("O_")}
    for i, e in enumerate(events):
        if e["activity"] == CREATE and e["event_id"]:
            versions[_record(e)].append(i)
            scopes[e["event_id"]].add(_record(e))
    # The inherited constructor groups explicit owner claims by event key.
    # Namespace reused local keys without changing offer identifiers, raw
    # references or the set of independently reported scores for each offer.
    local = list(events)
    for (_, _, eid), ids in versions.items():
        if len(scopes[eid]) > 1 and eid not in known:
            for i in ids:
                if events[i]["offer_id"]:
                    # Source IDs are printable, so this internal key cannot collide.
                    local[i] = dict(events[i], event_id=f"\0record:{ids[0]}")
    graph = EvidenceGraph(local)
    for i in graph.creations:
        graph.nodes[i]["eid"] = events[i]["event_id"]
    for ids in versions.values():
        owners = {graph.nodes[i]["owner"] for i in ids} - {None}
        if len(owners) != 1:
            continue
        (owner,) = owners
        if owner in graph.conflicts:
            continue
        for i in ids:
            if not graph.nodes[i]["owner"]:
                eid = graph.nodes[i]["eid"]
                # Keep a partial copy as potential counterevidence, not as a new owner.
                graph.by_owner[owner].append(i)
                graph.edges["SAME_CREATION_RECORD"].append([i, owner])
                if i in graph.unlinked[eid]:
                    graph.unlinked[eid].remove(i)
    return graph


def _integrity(rows, graph, anchor, proof):
    """Account for the rows that caused a collision, including indirect aliases."""
    owner = anchor["offer_id"]
    gaps = set(proof["gaps"])
    refs = set(proof["witnesses"])
    if anchor["time"] is None:
        gaps.discard("creation")
    aliases = {rows[i]["event_id"] for i in graph.conflicts.get(owner, [])}
    if aliases:
        for row in rows:
            if row["offer_id"] in aliases and row["activity"].startswith("O_"):
                refs.add(row["event_node"])
    # EventID is not an activity discriminator in the BPIC input contract.
    collisions = [
        rows[i]
        for i in graph.creations
        if anchor["event_id"] and _record(rows[i]) == _record(anchor)
    ]
    if collisions:
        gaps.add("identity")
        refs.update(e["event_node"] for e in collisions)
        proof["confirmed"] = None
        if proof["status"] != "CONFLICT":
            proof["status"] = "INSUFFICIENT"

    times = defaultdict(set)
    for i in graph.by_owner.get(owner, ()):
        row = rows[i]
        if row["event_id"] and row["time"] and row["lifecycle"] == "complete":
            times[_record(row)].add(timestamp(row["time"]))
    if any(len(v) > 1 for v in times.values()):
        gaps.add("conflicting_time")
        proof["status"] = "CONFLICT"

    proof["witnesses"] = [e["event_node"] for e in rows if e["event_node"] in refs]
    proof["gaps"] = sorted(gaps)
    # A discrepancy in the date requires checking the original record.
    request_gaps = (gaps - {"conflicting_time"}) | (
        {"time"} if "conflicting_time" in gaps else set()
    )
    proof["requests"] = next_requests(request_gaps)
    proof["minimal_requests"] = minimal_requests(request_gaps)
    proof["signal"] = (
        proof["status"] if proof["status"] in ("POSITIVE", "ZERO") else None
    )
    proof["consistency"] = (
        "conflict"
        if proof["status"] == "CONFLICT"
        else "incomplete"
        if gaps
        else "observed_consistent"
    )
    proof["owner_verified"] = proof["confirmed"] is not None
    cutoff = timestamp(anchor["time"])
    proof["observed_score_signs"] = sorted(
        {
            "POSITIVE" if n["score"] else "ZERO"
            for n in graph.nodes.values()
            if n["activity"] == CREATE
            and n["witness"] in refs
            and n["life"] == "complete"
            and n["score"] is not None
            and n["time"] is not None
            and cutoff is not None
            and n["time"] < cutoff
        }
    )


def assess(events, semantic=None):
    """Use only the visible prefix, preserving stable row references when filtering."""
    tagged = [
        dict(normalize(e), event_node=e.get("event_node") or f"row:{i}")
        for i, e in enumerate(events)
    ]
    if len({e["event_node"] for e in tagged}) != len(tagged):
        raise ValueError("Duplicate event nodes")
    if len({e.get("case_id") for e in tagged} - {None}) > 1:
        raise ValueError("One application per evidence graph")
    visible = [e for e in tagged if e["lifecycle"] in ("complete", "")]
    times = [timestamp(e["time"]) for e in visible]
    answers = []
    for i, anchor in enumerate(visible):
        if not is_anchor(anchor):
            continue
        cutoff = times[i]
        use = [
            k
            for k, t in enumerate(times)
            if t is None or (cutoff is not None and t <= cutoff)
        ]
        rows = [visible[k] for k in use]
        graph = _graph(rows)
        result = graph.assess(use.index(i), semantic)
        _integrity(rows, graph, anchor, result)
        answers.append(result)
    return answers or [
        dict(
            EvidenceGraph([]).assess(None),
            signal=None,
            owner_verified=False,
            consistency="not_activated",
            observed_score_signs=[],
            minimal_requests=[],
        )
    ]
