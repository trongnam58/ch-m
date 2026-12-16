"""Single-query technical screening. No labels or application metadata enter infer()."""

import sqlite3
from contextlib import closing

from src.evaluation import loan_retrieval as retrieval
from src.kg import loan_encoder
from src.loan_v3.common import CONFIG, ROOT, read
from src.loan_v3.reasoning import CREATE, EvidenceGraph, timestamp

METHODS = tuple(CONFIG["methods"])
CONTROLS = ("latest", "one_returned", "exact_name", "sql_guard")
BUDGET = CONFIG["budget"]
DEFAULT_ENCODER = ROOT / "results/loan/encoder"


def rankings(encoder):
    vocab = sorted(read(ROOT / "data/processed/loan_policy_2008_48.json")["activities"])
    scores = loan_encoder.rank(
        encoder, {"create": "Create offer", "support": CONFIG["neural_query"]}, vocab
    )
    return {q: {r["activity"]: r["cosine"] for r in rows} for q, rows in scores.items()}


def row(status="INSUFFICIENT", confirmed=None, candidates=()):
    return {
        "status": status,
        "confirmed": confirmed,
        "candidates": list(dict.fromkeys(candidates))[:BUDGET],
        "requests": [],
    }


def named(pattern):
    return {"positive_recorded": "POSITIVE", "only_zero_recorded": "ZERO"}.get(
        pattern, "INSUFFICIENT"
    )


def bounded(proof):
    # Do not arbitrarily promote a single owner out of a tied band at the cutoff.
    options = proof["candidates"]
    shown = options[:BUDGET]
    for band in proof["ties"]:
        if set(shown) & set(band) and not set(band) <= set(shown):
            shown = [c for c in shown if c not in band]
    return {
        k: proof[k]
        for k in (
            "status",
            "confirmed",
            "requests",
            "gaps",
            "witnesses",
            "possible_signals",
        )
    } | {
        "candidates": shown,
        "pool_size": len(options),
        "top_tied": any(options[0] in band for band in proof["ties"] if options),
    }


def sql_guard(db, anchor, trigger, exact, valid_signal):
    """Give the independent relational control an explicit conflict state too."""
    if not anchor:
        return row()
    # sql_hits populates events from complete, visible rows. No graph relations are used.
    conflicts, count, unknown, low, high = db.execute(
        """
        SELECT COALESCE(SUM(CASE WHEN c.offer IS NOT NULL AND c.known_id IS NOT NULL
                                     AND c.offer != c.known_id THEN 1 ELSE 0 END),0),
               COUNT(*),
               SUM(CASE WHEN c.time IS NULL OR c.time >= a.time OR c.score IS NULL OR CAST(c.score AS REAL) < 0 THEN 1 ELSE 0 END),
               MIN(CAST(c.score AS REAL)),MAX(CAST(c.score AS REAL))
        FROM events c JOIN events a ON a.node=?
        WHERE c.act='O_Create Offer' AND (c.known_id=a.offer OR c.offer=a.offer)
    """,
        (trigger,),
    ).fetchone()
    if conflicts:
        return row("CONFLICT")
    candidates = [anchor] if exact else []
    if count and low != high:
        return row("CONFLICT", anchor, candidates)
    if not count or unknown or not exact or valid_signal is None:
        return row("INSUFFICIENT", anchor, candidates)
    return row("POSITIVE" if low > 0 else "ZERO", anchor, candidates)


def infer(events, db, ranks):
    """All methods receive the same observed prefix. Keys are local row numbers."""
    evidence = EvidenceGraph(events)
    if len(evidence.acceptances) > 1:
        raise ValueError("D4 expects one acceptance per query")
    if not evidence.acceptances:
        return {m: row("NOT_ACTIVATED") for m in METHODS + CONTROLS}
    t = evidence.acceptances[0]
    anchor = events[t]["offer_id"]
    nodes = {
        str(i): {
            "label": "Event",
            "activity": e["activity"],
            "timestamp": e["time"],
            "lifecycle": e["lifecycle"],
            "event_id": e["event_id"],
            "raw_offer_id": e["offer_id"],
            "raw_credit_score": e["score"],
        }
        for i, e in enumerate(events)
    }
    offers = sorted({e["offer_id"] for e in events if e["offer_id"]})
    keys = retrieval.application_hits(nodes).get(str(t), set())

    def order(found):
        return sorted(found, key=lambda k: (-timestamp(nodes[k]["timestamp"]), int(k)))

    def owners(found):
        return [
            o
            for k in order(found)
            if (o := nodes[k]["raw_offer_id"] or nodes[k]["event_id"])
        ]

    def b34(record):
        item = record.get(str(t), {})
        witnesses = [a["event_node"] for a in item.get("earlier_creations", [])]
        return row(
            named(item.get("pattern")), anchor if witnesses else None, owners(witnesses)
        )

    broad = retrieval.signal(nodes, keys)
    if any(retrieval.signal(nodes, [k]) == "positive_recorded" for k in keys):
        broad = "positive_recorded"
    exact = retrieval.sql_hits(db, nodes, offers)[str(t)]
    graph = retrieval.graph_hits(nodes, offers)
    neural = retrieval.neural_hits(nodes, offers, ranks["create"], top_k=BUDGET)
    matched = retrieval.neural_hits(nodes, offers, {CREATE: 1.0}, top_k=BUDGET)
    proof = bounded(evidence.assess(t))
    proposed = bounded(evidence.assess(t, ranks["support"]))
    if any(
        proof[k] != proposed[k]
        for k in ("status", "confirmed", "requests", "witnesses")
    ):
        raise ValueError("A neural hint changed a symbolic proof")
    latest = owners(keys)[:1]
    returned = {oid for weight, _, oid in evidence.rank(t) if weight > 0}
    # Two ranking-only controls never claim a verified identity.
    return {
        "B1": row(named(broad), None, owners(keys)),
        "B2": row(
            named(retrieval.signal(nodes, exact)),
            anchor if exact else None,
            owners(exact),
        ),
        "B3": b34(graph),
        "B4": b34(neural),
        "B5": proof,
        "B6": proposed,
        "latest": row(candidates=latest),
        "one_returned": row(candidates=sorted(returned) if len(returned) == 1 else []),
        "exact_name": b34(matched),
        "sql_guard": sql_guard(
            db, anchor, str(t), exact, retrieval.signal(nodes, exact)
        ),
    }


def predict(blind, ranks):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE events(node TEXT,act TEXT,offer TEXT,known_id TEXT,time INTEGER,score TEXT)"
        )
        for sample in blind:
            if set(sample) != {"uid", "events"} or any(
                set(e) != set(CONFIG["visible"]) for e in sample["events"]
            ):
                raise ValueError("Unexpected field in blind query")
            methods = infer(sample["events"], db, ranks)
            if any(len(r["candidates"]) > BUDGET for r in methods.values()):
                raise ValueError("Unequal retrieval budget")
            yield {"uid": sample["uid"], "methods": methods}
