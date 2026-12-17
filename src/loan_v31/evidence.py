"""Local evidence views. Never alter the source events or infer a missing owner from rank."""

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


def score_text(value):
    text = clean(value)
    if text is None or not re.fullmatch(
        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", text
    ):
        return None
    n = Decimal(text)
    return text if n.is_finite() and n >= 0 else None


def normalize(event):
    e = dict(event)
    for name in ("event_id", "offer_id", "time"):
        e[name] = clean(e.get(name))
    e["lifecycle"] = (clean(e.get("lifecycle")) or "").lower()
    e["score"] = score_text(e.get("score"))
    return e


def is_anchor(e):
    return e["activity"] == ACCEPT and e["lifecycle"] in ("", "complete")


def next_requests(gaps):
    gaps = set(gaps)
    # The acceptance record may answer both identity and date.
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


def _graph(events):
    graph = EvidenceGraph(events)
    versions = defaultdict(list)
    for i in graph.creations:
        row = events[i]
        if row["event_id"]:
            versions[row.get("source"), row["event_id"]].append(i)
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
                # Include contrary evidence in the check without rewriting the raw owner.
                graph.by_owner[owner].append(i)
                graph.edges["SAME_CREATION_RECORD"].append([i, owner])
                if i in graph.unlinked[eid]:
                    graph.unlinked[eid].remove(i)
    return graph


def assess(events, semantic=None):
    """One technical check per possible acceptance in a single application."""
    tagged = [
        dict(normalize(e), event_node=e.get("event_node") or f"row:{i}")
        for i, e in enumerate(events)
    ]
    if len({e["event_node"] for e in tagged}) != len(tagged):
        raise ValueError("Duplicate event nodes")
    if len({e.get("case_id") for e in tagged} - {None}) > 1:
        raise ValueError("One application per evidence graph")
    times = [timestamp(e["time"]) for e in tagged]
    answers = []
    for i, anchor in enumerate(tagged):
        if not is_anchor(anchor):
            continue
        cutoff = times[i]
        use = [
            k
            for k, t in enumerate(times)
            if t is None or (cutoff is not None and t <= cutoff)
        ]
        visible = [tagged[k] for k in use]
        graph = _graph(visible)
        result = graph.assess(use.index(i), semantic)
        gaps = set(result["gaps"])
        if cutoff is None:
            # No dated event can yet prove precedence. Verify the anchor first.
            gaps.discard("creation")
        result["gaps"] = sorted(gaps)
        result["requests"] = next_requests(gaps)
        result["signal"] = (
            result["status"] if result["status"] in ("POSITIVE", "ZERO") else None
        )
        result["consistency"] = (
            "conflict"
            if result["status"] == "CONFLICT"
            else "incomplete"
            if gaps
            else "observed_consistent"
        )
        result["owner_verified"] = result["confirmed"] is not None
        result["observed_score_signs"] = sorted(
            {
                "POSITIVE" if node["score"] else "ZERO"
                for node in graph.nodes.values()
                if node["activity"] == CREATE
                and node["witness"] in result["witnesses"]
                and node["life"] == "complete"
                and node["score"] is not None
                and node["time"] is not None
                and cutoff is not None
                and node["time"] < cutoff
            }
        )
        answers.append(result)
    if not answers:
        answers.append(
            dict(
                EvidenceGraph([]).assess(None),
                signal=None,
                owner_verified=False,
                consistency="not_activated",
                observed_score_signs=[],
            )
        )
    return answers
