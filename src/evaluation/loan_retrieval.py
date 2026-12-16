"""Paired BPIC O_Create Offer retrieval study. The original IDs are a technical reference."""

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

import pandas as pd

from src.kg.loan_reasoner import credit_screening

SCENARIOS = {
    "E0": "Unmodified",
    "E1": "Mask 10% of acceptance OfferIDs by deterministic sampling",
    "E2": "Mask 30% of acceptance OfferIDs by deterministic sampling",
    "E3": "Hide creation timestamps",
    "E4": "Hide credit scores",
    "E5": "Cross-assign creation OfferIDs in multi-offer cases; keep original EventIDs",
    "E6": "Cut the trace before the last acceptance",
    "E7": "Inject a contradictory score on a second creation row",
    "E8": "Remove creation lifecycle",
    "E9": "Insert a distractor offer creation with a different owner",
    "E10": "Reduce temporal precision to UTC calendar days",
    "E11": "Change an irrelevant annotation without changing any evidence",
}


def ratio(n, d):
    return n / d if d else None


def metrics(counts):
    return {
        **{
            k: counts[k]
            for k in (
                "queries",
                "reference",
                "retrieved",
                "correct",
                "cross_offer",
                "abstained",
                "wrong_signal",
                "missing_anchor",
            )
        },
        "evidence_precision": ratio(counts["correct"], counts["retrieved"]),
        "evidence_recall": ratio(counts["correct"], counts["reference"]),
        "cross_offer_rate": ratio(counts["cross_offer"], counts["retrieved"]),
        "anchor_coverage": ratio(
            counts["queries"] - counts["missing_anchor"], counts["queries"]
        ),
        "recall_given_anchor": ratio(counts["correct"], counts["anchored_reference"]),
        "signal_coverage": ratio(
            counts["queries"] - counts["abstained"], counts["queries"]
        ),
    }


def reviewed_evidence(rows, references, knowledge):
    """Compare distinct event nodes per labelled offer and role, including explicit empty sets."""
    expected = {}
    allowed = {
        (s.removeprefix("norm:"), t.removeprefix("role:"))
        for s, relation, t in knowledge["edges"]
        if relation == "EVIDENCED_BY"
    }
    for r in references:
        key = r["case_id"], r["offer_id"], r["clause"], r["role"]
        events = r["event_nodes"]
        if (
            key in expected
            or not all(key)
            or key[2:] not in allowed
            or not isinstance(events, list)
            or not all(isinstance(n, str) and n.strip() for n in events)
            or len(events) != len(set(events))
            or not r["basis"].strip()
            or not r["reviewer"].strip()
        ):
            raise ValueError(f"Invalid evidence reference: {key}")
        expected[key] = set(events)
    if not expected:
        raise ValueError("Empty reference set")
    counts = {
        name: Counter() for name in ("approved", "candidate_pool", "first_candidate")
    }
    for row in rows:
        prefix = row["case_id"], row["offer_id"], row["clause"]
        for role in {role for clause, role in allowed if clause == row["clause"]}:
            key = (*prefix, role)
            if key not in expected:
                continue
            gold = expected.pop(key)
            facts = [e for e in row["evidence"] if e["role"] == role]
            approved = {
                e["event_node"] for e in facts if e["graph_path"][-1][1] == "SUPPORTS"
            }
            hints = [e for e in row["diagnostics"]["hints"] if e["role"] == role]
            ranking = {
                s["activity"]: s["cosine"]
                for s in knowledge["nodes"]["role:" + role].get("filtered_ranking", [])
            }
            candidates = sorted(
                facts + hints,
                key=lambda e: (
                    e["event_node"] not in approved,
                    -ranking.get(e["activity"], -2),
                    e["event_node"],
                ),
            )
            pool = list(dict.fromkeys(e["event_node"] for e in candidates))
            for name, found in (
                ("approved", approved),
                ("candidate_pool", set(pool)),
                ("first_candidate", set(pool[:1])),
            ):
                counts[name].update(
                    queries=1,
                    reference=len(gold),
                    retrieved=len(found),
                    correct=len(found & gold),
                    exact=int(found == gold),
                )
    if expected:
        raise ValueError(
            f"Reference does not match any prediction: {next(iter(expected))}"
        )
    return {
        name: {
            **c,
            "precision": ratio(c["correct"], c["retrieved"]),
            "recall": ratio(c["correct"], c["reference"]),
            "exact_fraction": ratio(c["exact"], c["queries"]),
        }
        for name, c in counts.items()
    }


def perturb(nodes, offers, scenario, seed, case):
    """Apply the same perturbation to all four methods before retrieval."""
    result = {}
    cutoff = max(
        (
            pd.Timestamp(n["timestamp"])
            for n in nodes.values()
            if n["activity"] == "O_Accepted" and n["timestamp"]
        ),
        default=None,
    )
    for key, original in nodes.items():
        node = dict(original)
        if scenario == "E10" and node["timestamp"]:
            node["timestamp"] = pd.Timestamp(node["timestamp"]).floor("D").isoformat()
        if scenario == "E11":
            node["annotation"] = "irrelevant"
        if (
            scenario == "E6"
            and cutoff is not None
            and (not node["timestamp"] or pd.Timestamp(node["timestamp"]) >= cutoff)
        ):
            continue
        if node["activity"] == "O_Accepted":
            if scenario in ("E1", "E2"):
                token = json.dumps([seed, case, key]).encode()
                if int(hashlib.sha256(token).hexdigest(), 16) % 100 < (
                    10 if scenario == "E1" else 30
                ):
                    node["raw_offer_id"] = None
        elif node["activity"] != "O_Create Offer":
            pass
        elif scenario == "E8":
            node["lifecycle"] = ""
        elif scenario == "E9":
            result["distractor:" + key] = dict(
                node, raw_offer_id="other:" + key, event_id="other:" + key
            )
        elif scenario == "E3":
            node["timestamp"] = None
        elif scenario == "E4":
            node["raw_credit_score"] = None
        elif scenario == "E5" and len(offers) > 1:
            owner = node["raw_offer_id"] or node["event_id"]
            if owner in offers:
                node["raw_offer_id"] = offers[(offers.index(owner) + 1) % len(offers)]
        elif scenario == "E7" and node["raw_credit_score"] is not None:
            try:
                value = float(node["raw_credit_score"])
            except ValueError:
                value = None
            if value is not None and value >= 0:
                result["injected:" + key] = dict(
                    node, raw_credit_score="0" if value else "1"
                )
        result[key] = node
    return result


def sql_hits(db, nodes, offers):
    """Independent relational baseline on the same raw-ID projection, with strict time order."""
    db.execute("DELETE FROM events")
    db.executemany(
        "INSERT INTO events VALUES(?,?,?,?,?,?)",
        (
            (
                key,
                n["activity"],
                n.get("raw_offer_id"),
                n["event_id"] if n["event_id"] in offers else None,
                pd.Timestamp(n["timestamp"]).value if n["timestamp"] else None,
                n.get("raw_credit_score"),
            )
            for key, n in nodes.items()
            if n["lifecycle"].lower() == "complete"
        ),
    )
    found = defaultdict(set)
    for trigger, creation in db.execute("""
        SELECT a.node, c.node FROM events a JOIN events c
        ON c.time < a.time AND COALESCE(c.offer,c.known_id) = a.offer
        WHERE a.act='O_Accepted' AND c.act='O_Create Offer'
        AND (c.known_id IS NULL OR c.offer IS NULL OR c.offer = c.known_id)
    """):
        found[trigger].add(creation)
    return found


def signal(nodes, keys):
    try:
        values = {float(nodes[k]["raw_credit_score"]) for k in keys}
    except (ValueError, TypeError):
        return None
    if values == {0}:
        return "only_zero_recorded"
    if values and all(0 < v < float("inf") for v in values):
        return "positive_recorded"
    return None


def application_hits(nodes):
    # This baseline never inspects an OfferID, including when choosing anchors.
    raw = {
        k: n
        for k, n in nodes.items()
        if n["lifecycle"].lower() == "complete" and n["timestamp"]
    }
    creations = {
        k: pd.Timestamp(n["timestamp"])
        for k, n in raw.items()
        if n["activity"] == "O_Create Offer"
    }
    return {
        k: {c for c, t in creations.items() if t < pd.Timestamp(n["timestamp"])}
        for k, n in raw.items()
        if n["activity"] == "O_Accepted"
    }


def graph_hits(nodes, offers):
    projection = credit_screening(
        {"nodes": nodes, "credit_screening_source": "raw_event_fields_v1"}, offers
    )
    return {
        h["trigger"]["event_node"]: h["offer_screen"]
        for group in projection["accepted_offers"].values()
        for h in group
    }


def neural_hits(nodes, offers, scores, top_k=3):
    """Rank actual preceding events, then require the exact relationship and owner."""
    hits = graph_hits(nodes, offers)
    for trigger, record in hits.items():
        cutoff = nodes[trigger]["timestamp"]
        if not cutoff:
            continue
        ranked = sorted(
            (
                k
                for k, n in nodes.items()
                if n["lifecycle"].lower() == "complete"
                and n["timestamp"]
                and pd.Timestamp(n["timestamp"]) < pd.Timestamp(cutoff)
            ),
            key=lambda k: (
                -scores.get(nodes[k]["activity"], -2),
                -pd.Timestamp(nodes[k]["timestamp"]).value,
                k,
            ),
        )
        candidates = set(ranked[:top_k])
        earlier = record["earlier_creations"]
        record["earlier_creations"] = [
            e for e in earlier if e["event_node"] in candidates
        ]
        # A neural shortlist must never clear a conflict or authorize a partial match.
        if len(record["earlier_creations"]) != len(earlier):
            record["pattern"] = "incomplete_shortlist"
    return hits


def study(graphs, seed, stress, ranking=None, *, timing=False):
    from time import perf_counter

    methods = ["application", "sql", "graph"]
    if ranking:
        methods.append("neural_graph")
    scores = {s["activity"]: s["cosine"] for s in (ranking or [])}
    duration = Counter()
    scenarios = list(SCENARIOS) if stress else ["E0"]
    results = {
        s: {
            group: {method: Counter() for method in methods}
            for group in ("all", "multi_offer")
        }
        for s in scenarios
    }
    changed = Counter()
    exclusions = Counter()
    case_count = 0
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE events(node TEXT,act TEXT,offer TEXT,known_id TEXT,time INTEGER,score TEXT)"
        )
        for graph in graphs:
            case_count += 1
            if graph.get("credit_screening_source") != "raw_event_fields_v1":
                raise ValueError("Rebuild context with raw creation/acceptance fields")
            offers = sorted(
                n["offer_id"] for n in graph["nodes"].values() if n["label"] == "Offer"
            )
            original = {
                k: n
                for k, n in graph["nodes"].items()
                if n["label"] == "Event" and n["lifecycle"].lower() == "complete"
            }
            owners, reference = {}, {}
            for key, n in original.items():
                if n["activity"] != "O_Create Offer":
                    continue
                raw, eid = n["raw_offer_id"], n["event_id"]
                if raw and eid in offers and raw != eid:
                    exclusions["conflicting_creation_ids"] += 1
                    continue
                if (raw or eid) in offers:
                    owners[key] = raw or eid
            for key, n in original.items():
                if n["activity"] != "O_Accepted":
                    continue
                oid = n["raw_offer_id"]
                if oid not in offers or not n["timestamp"]:
                    exclusions["unresolved_trigger"] += 1
                    continue
                gold = {
                    k
                    for k, owner in owners.items()
                    if owner == oid
                    and original[k]["timestamp"]
                    and pd.Timestamp(original[k]["timestamp"])
                    < pd.Timestamp(n["timestamp"])
                }
                if not gold:
                    exclusions["no_reference_creation"] += 1
                    continue
                reference[key] = (oid, gold)
            if not reference:
                continue
            for scenario in scenarios:
                nodes = perturb(original, offers, scenario, seed, graph["case_id"])
                changed[scenario] += nodes != original
                start = perf_counter()
                app = application_hits(nodes)
                duration["application"] += perf_counter() - start
                start = perf_counter()
                sql = sql_hits(db, nodes, offers)
                sql_anchors = {
                    k
                    for k, n in nodes.items()
                    if n["activity"] == "O_Accepted"
                    and n["lifecycle"].lower() == "complete"
                    and n["timestamp"]
                    and n["raw_offer_id"] in offers
                }
                duration["sql"] += perf_counter() - start
                start = perf_counter()
                indexed = {"graph": graph_hits(nodes, offers)}
                duration["graph"] += perf_counter() - start
                if ranking:
                    start = perf_counter()
                    indexed["neural_graph"] = neural_hits(nodes, offers, scores)
                    duration["neural_graph"] += perf_counter() - start
                for trigger, (target, gold) in reference.items():
                    truth = signal(original, gold)
                    for method in methods:
                        start = perf_counter()
                        if method in indexed:
                            anchor = trigger in indexed[method]
                            records = indexed[method].get(trigger, {})
                            retrieved = {
                                w["event_node"]
                                for w in records.get("earlier_creations", [])
                            }
                            pattern = records.get("pattern")
                        else:
                            anchor = trigger in (
                                sql_anchors if method == "sql" else app
                            )
                            retrieved = (
                                sql[trigger]
                                if method == "sql"
                                else app.get(trigger, set())
                            )
                            pattern = signal(nodes, retrieved)
                            if method == "application" and any(
                                signal(nodes, [k]) == "positive_recorded"
                                for k in retrieved
                            ):
                                pattern = "positive_recorded"
                        duration[method] += perf_counter() - start
                        resolved = pattern in (
                            "positive_recorded",
                            "only_zero_recorded",
                        )
                        for group in (
                            ["all", "multi_offer"] if len(offers) > 1 else ["all"]
                        ):
                            count = results[scenario][group][method]
                            count.update(
                                queries=1,
                                reference=len(gold),
                                retrieved=len(retrieved),
                                correct=len(gold & retrieved),
                                cross_offer=sum(
                                    (k in owners and owners[k] != target)
                                    or (
                                        scenario == "E9"
                                        and k.startswith("distractor:")
                                        and k not in original
                                    )
                                    for k in retrieved
                                ),
                                missing_anchor=int(not anchor),
                                anchored_reference=len(gold) if anchor else 0,
                                abstained=int(not resolved),
                                wrong_signal=int(
                                    resolved and truth is not None and truth != pattern
                                ),
                            )
    return {
        "task": "Earlier creation rows per accepted offer. Original identifiers, not legal labels.",
        "applications": case_count,
        "methods": methods,
        "neural_event_top_k": 3 if ranking else None,
        "neural_activity_ranking": ranking or [],
        **(
            {"retrieval_seconds_excluding_encoder_and_scoring": dict(duration)}
            if timing
            else {}
        ),
        "seed": seed,
        "excluded": exclusions,
        "scenarios": {
            s: {
                "description": SCENARIOS[s],
                "changed_applications": changed[s],
                **{
                    group: {m: metrics(counts) for m, counts in methods.items()}
                    for group, methods in groups.items()
                },
            }
            for s, groups in results.items()
        },
    }
