"""Six object-scoped trace checks. A legal finding always requires separate evidence."""

from collections import Counter, defaultdict

from src.loan_v3.common import key

from . import CODES, PLAN, engine, metrics, oracle
from . import model as m


def inspect(cid, events, channel, source, compare=True):
    index = {e.pos: e for e in events}
    if len(index) != len(events):
        raise ValueError("Non-unique source positions")
    graph = engine.Graph(events)
    application = engine.application_graph(graph.events, channel) if compare else None
    decisions = engine.object_panel(events, channel)
    for code, result in decisions.items():
        if compare:
            result["application"] = application[code]["status"]
        result["clause"] = m.CONTRACTS[code].clause
        for proof in result["anchors"]:
            event = index[proof["anchor"]]
            proof["owner"] = event.owner
            proof["origin_rows"] = [e.pos for e in graph.origins.get(event.owner, ())]
    return {
        "case": cid,
        "channel": channel,
        "input": source,
        "trace": decisions,
        "legal_verdict": None,
        "duplicates": {str(i): v for i, v in graph.copies.items()},
        "events": [
            {
                "row": i,
                "event": e.eid,
                "offer": e.owner,
                "activity": e.act,
                "utc_ns": e.time,
                "lifecycle": e.life,
                "terms": e.terms,
                "fingerprint": key(e.signature()),
            }
            for i, e in index.items()
        ],
    }


def queue(record):
    needs = defaultdict(list)
    for k, rule in record["trace"].items():
        for item in rule["anchors"]:
            for request in item["requests"]:
                owner = item["owner"]
                group = ("offer", owner) if owner else ("event", item["anchor"])
                needs[group, request].append(
                    {
                        "code": k,
                        "row": item["anchor"],
                        "reason": item["reason"],
                        "state": item["status"],
                    }
                )
    for (group, request), items in needs.items():
        yield {
            "case": record["case"],
            "channel": record["channel"],
            "input": record["input"],
            "scope": group[0],
            "id": group[1],
            "request": request,
            "items": items,
        }


def screen(logs, source, semantic=None):
    """Serve incomplete traces without accessing a reference or the old evaluator."""
    from .comparators import ranked

    records = []
    requests = []
    states = Counter()
    for cid, events in logs.items():
        graph = engine.Graph(events)
        safe = tuple(
            e
            for e in graph.events
            if graph.edge(e) is None
            or (
                not e.owner
                and e.life == "complete"
                and e.eid
                and e.eid not in graph.conflicts
            )
        )
        suggestions = ranked(safe, semantic)
        for ch in PLAN["channels"]:
            record = inspect(cid, events, ch, source, compare=False)
            records.append(record)
            states.update(r["status"] for r in record["trace"].values())
            for item in queue(record):
                if item["scope"] == "event" and item["id"] in suggestions:
                    item["unverified_candidates"] = suggestions[item["id"]][
                        : PLAN["retrieval"]["budget"]
                    ]
                requests.append(item)
    return {
        "cases.jsonl": records,
        "queue.jsonl": requests,
        "summary.json": {
            "scope": PLAN["scope"],
            "applications": len(logs),
            "requests": len(requests),
            "states_both_channels": dict(states),
            "ranking": "MiniLM" if semantic else "chronological",
        },
    }


def audit(records, logs):
    """Measure a single valid witness per activation, allowing alternative proofs."""
    summary = {}
    for channel in PLAN["channels"]:
        stats = {k: Counter() for k in CODES}
        refs = Counter()
        changes = set()
        for row in records:
            if row["channel"] != channel:
                continue
            cid = row["case"]
            events = logs[cid]
            lookup = {e.pos: e.eid for e in events}
            expected = oracle.evidence(events, either=channel == "either")
            for k, r in row["trace"].items():
                different = r["application"] != r["status"]
                stats[k].update(
                    active=int(r["status"] != "INACTIVE"),
                    application_pass=int(r["application"] == "SATISFIED"),
                    object_pass=int(r["status"] == "SATISFIED"),
                    changed=int(different),
                    anchors=r["n"],
                )
                if different:
                    changes.add(cid)
                got = {
                    lookup[a["anchor"]]: lookup[a["witness"]]
                    for a in r["anchors"]
                    if a["status"] == "SATISFIED"
                }
                truth = {
                    anchor: choices
                    for anchor, choices in expected[k].items()
                    if choices
                }
                hits = sum(doc in truth.get(anchor, ()) for anchor, doc in got.items())
                refs.update(
                    proposed=len(got),
                    required=len(truth),
                    valid=hits,
                    exact=int(hits == len(got) == len(truth) and bool(truth or got)),
                    pairs=int(bool(truth or got)),
                )
        summary[channel] = {
            "changed_applications": len(changes),
            "by_rule": stats,
            "evidence": {
                **refs,
                "precision": metrics.ratio(refs["valid"], refs["proposed"]),
                "recall": metrics.ratio(refs["valid"], refs["required"]),
                "exact_match": metrics.ratio(refs["exact"], refs["pairs"]),
            },
        }
    return summary


def workflow(logs, source):
    records = [
        inspect(cid, rows, ch, source)
        for cid, rows in logs.items()
        for ch in PLAN["channels"]
    ]
    requests = [q for record in records for q in queue(record)]
    report = {
        "applications": len(logs),
        "events": sum(map(len, logs.values())),
        "requests": len(requests),
        "channels": audit(records, logs),
        "scope": PLAN["scope"],
    }
    return {"cases.jsonl": records, "queue.jsonl": requests, "summary.json": report}
