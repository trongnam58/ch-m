"""Grounded legal and business vocabulary. Neural rankings never authorize mappings."""

import json
import re
from collections import defaultdict
from pathlib import Path

from src.kg import loan_encoder
from src.kg.loan_reasoner import creation_owner

DOMAIN = Path(__file__).resolve().parents[2] / "configs/loan_domain.json"
ACTORS = {
    "Art5(1)": "creditor_and_intermediary_where_applicable",
    "Art6(1)": "creditor_and_intermediary_where_applicable",
    "Art8(1)": "creditor",
    "Art8(2)": "creditor",
    "Art11(1)": "provider_to_be_verified",
    "Art14(1)": "consumer",
}
EXCEPTIONS = {"Art5(1)": "Art5(3)", "Art6(1)": "Art6(7)", "Art11(1)": "Art11(2)"}
# Index text for review only. A modal word alone never defines an executable rule.
MARKERS = re.compile(
    r"\b(?P<PROHIBITED>shall not|may not|must not|is prohibited)\b|"
    r"\b(?P<RIGHT>shall have (?:the |a )?(?:right|period)|shall be entitled)\b|"
    r"\b(?P<DUTY>shall|must)\b",
    re.IGNORECASE,
)


def build_knowledge(kg, catalog, mapping, encoder=None):
    """Extend the source KG by ID. Only reference components specify object/time roles."""
    domain = json.loads(DOMAIN.read_text(encoding="utf8"))
    nodes, edges = {}, []
    for n in kg["policy"]["nodes"]:
        if n["label"] not in ("Article", "Paragraph", "Annex"):
            continue
        clause = n["id"]
        text = n["props"].get("text", "")
        nodes[clause] = {"label": "Source", "policy_node": clause}
        # Preserve the national-law qualification. This requires documents outside the event log.
        if clause == "Art22(2)" and "consumers may not waive the rights" in text:
            nodes["actor:consumer"] = {"label": "Actor"}
            nodes["norm:Art22(2)"] = {
                "label": "DocumentReview",
                "quote": text,
                "span": [0, len(text)],
                "component": "Review waiver terms against the applicable national implementation.",
                "executable": False,
            }
            edges.extend(
                [
                    ["actor:consumer", "PROHIBITED", "norm:Art22(2)"],
                    ["norm:Art22(2)", "GROUNDED_IN", clause],
                ]
            )
        for match in MARKERS.finditer(text):
            key = f"mention:{clause}:{match.start()}"
            nodes[key] = {
                "label": "DraftMention",
                "span": list(match.span()),
                "quote": match.group(),
            }
            edges.append([clause, match.lastgroup, key])
    for e in kg["policy"]["edges"]:
        if e["source"] in nodes and e["target"] in nodes:
            edges.append([e["source"], e["type"], e["target"]])
    selected_roles = sorted({r for spec in catalog.values() for r in spec["roles"]})
    vocab = sorted(kg["activities"])
    queries = {r: domain[r]["description"] for r in selected_roles}
    queries["offer_creation_search"] = "Create offer"
    scores = loan_encoder.rank(encoder, queries, vocab) if encoder else {}
    for activity in vocab:
        nodes["activity:" + activity] = {"label": "Activity", "name": activity}
    for role in selected_roles:
        rid = "role:" + role
        entry, channel = domain[role], mapping[role]
        nodes[rid] = {
            "label": "EvidenceRole",
            "name": role,
            "description": entry["description"],
            "request": entry["request"],
            "basis": entry["basis"],
            "channel": channel.model_dump(),
        }
        allowed = set(entry["candidates"]) | set(entry.get("indicators", {}))
        for act in sorted(allowed.intersection(vocab)):
            relation = (
                "INDICATED_BY"
                if act in entry.get("indicators", {})
                else "CANDIDATE_FOR"
            )
            edges.append([rid, relation, "activity:" + act])
        if channel.activity:
            if channel.activity not in vocab:
                raise ValueError(f"Unknown evidence activity: {channel.activity}")
            edges.append(
                [
                    rid,
                    "VERIFIED_CHANNEL" if channel.approved else "PROPOSED_CHANNEL",
                    "activity:" + channel.activity,
                ]
            )
        if encoder:
            # Preserve the raw nearest neighbours for audit and rank only graph-compatible alternatives.
            nodes[rid]["semantic_top3"] = scores[role][:3]
            nodes[rid]["filtered_ranking"] = [
                s for s in scores[role] if s["activity"] in allowed
            ]
    for clause, spec in catalog.items():
        norm = "norm:" + clause
        actor = "actor:" + ACTORS.get(clause, "unresolved")
        nodes[actor] = {"label": "Actor"}
        nodes[norm] = {
            "label": "ReferenceComponent",
            "component": spec["component"],
            "kind": spec["kind"],
        }
        nodes["rule:" + clause] = {
            "label": "RuleReference",
            "rule_node": "rule:" + clause,
        }
        edges.append(["rule:" + clause, "CHECK_AGAINST", norm])
        scope = "scope:" + clause
        nodes[scope] = {"label": "Scope", "requires_review": spec["scope"]}
        edges.extend(
            [
                [norm, "GROUNDED_IN", clause],
                [norm, "APPLIES_TO", scope],
                [actor, "RIGHT" if spec["kind"] == "right" else "DUTY", norm],
            ]
        )
        if EXCEPTIONS.get(clause) in nodes:
            edges.append([norm, "CHECK_EXCEPTION", EXCEPTIONS[clause]])
        roles = ["role:" + r for r in spec["roles"]]
        edges.extend([norm, "EVIDENCED_BY", role] for role in roles)
        if spec["kind"] == "precedence":
            edges.append([roles[0], "BEFORE", roles[1]])
        else:
            window = "window:" + clause
            nodes[window] = {
                "label": "NominalWindow",
                "calendar_days": 14,
                "exercise_optional": True,
            }
            edges.append([roles[-1], "WITHIN", window])
            edges.extend([window, "START_DEPENDS_ON", role] for role in roles[:2])
    return {
        "nodes": nodes,
        "edges": edges,
        "source_sha256": kg.get("source_sha256"),
        "creation_ranking": scores.get("offer_creation_search", []),
        "encoder": {
            "model": loan_encoder.MODEL,
            "revision": loan_encoder.REVISION,
            "sha256": loan_encoder.FILES,
        }
        if encoder
        else None,
        "semantics": "Draft mentions and ranked candidates require review. Only approved channels support a decision.",
    }


def candidate_index(knowledge):
    """Compile the allowed graph paths once per run, outside the case loop."""
    selectors = defaultdict(list)
    roles = defaultdict(list)
    for source, relation, target in knowledge["edges"]:
        if relation == "EVIDENCED_BY":
            roles[source.removeprefix("norm:")].append(target.removeprefix("role:"))
        if relation not in ("INDICATED_BY", "CANDIDATE_FOR"):
            continue
        role = knowledge["nodes"][source]
        act = knowledge["nodes"][target]["name"]
        score = next(
            (
                s["cosine"]
                for s in role.get("filtered_ranking", [])
                if s["activity"] == act
            ),
            None,
        )
        selectors[(act, role["channel"]["lifecycle"].lower())].append(
            (role["name"], relation, score)
        )
    return roles, selectors


def candidates(graph, offers, selectors):
    """Index optional hints on owned events. Unassigned events remain at application level."""
    hints = defaultdict(list)
    for owner, edge, eid in graph["edges"]:
        if edge != "HAS_EVENT":
            continue
        node = graph["nodes"][eid]
        act = node["activity"]
        offer = graph["nodes"][owner].get("offer_id")
        basis = node.get("link_basis") or ("OfferID" if offer else None)
        if act == "O_Create Offer":
            inferred, reason = creation_owner(
                node.get("raw_offer_id"), node["event_id"], offers
            )
            if reason == "conflicting_identifiers" or (
                inferred and offer and offer != inferred
            ):
                continue
            if not offer:
                offer, basis = inferred, reason
        for role, relation, score in selectors.get(
            (act, node["lifecycle"].lower()), ()
        ):
            hint = {
                "event_node": eid,
                "activity": act,
                "role": role,
                "edge": relation,
                "time": node["timestamp"],
                "offer_id": offer,
                "link_basis": basis,
            }
            if score is not None:
                hint["cosine"] = score
            if relation == "INDICATED_BY":
                hint["CreditScore"] = node.get("raw_credit_score")
            hints[offer, role].append(hint)
    return hints


def diagnose(row, roles, hints, mapping):
    """Show all blockers, including those hidden behind the first REVIEW reason."""
    if row["status"] == "OUT_OF_SCOPE":
        return {"blockers": [], "hints": []}
    gaps, suggestions = [], []
    if row["scope"] is None:
        gaps.append({"kind": "unconfirmed_scope"})
    observed = {(e["role"], e["event_node"]) for e in row["evidence"]}
    for role in roles:
        m = mapping[role]
        if not m.approved:
            gaps.append(
                {
                    "role": role,
                    "kind": "unverified_semantics" if m.activity else "missing_channel",
                }
            )
            suggestions.extend(
                h
                for h in hints.get((row["offer_id"], role), [])
                if row["offer_id"] and (role, h["event_node"]) not in observed
            )
        if not m.complete_history:
            gaps.append({"role": role, "kind": "coverage_unconfirmed"})
        if not any(e["role"] == role for e in row["evidence"]):
            gaps.append({"role": role, "kind": "no_linked_record"})
        if any(e["role"] == role for e in row["unassigned_evidence"]):
            gaps.append({"role": role, "kind": "unassigned_record"})
    if row["status"] == "REVIEW":
        gaps.append({"kind": row["reason"]})
    missing = [
        e["event_node"]
        for e in row["evidence"] + row["unassigned_evidence"]
        if not e["time"] or not e["event_id"]
    ]
    if missing:
        gaps.append({"kind": "missing_event_identity_or_time", "events": missing})
    suggestions.sort(key=lambda h: (-h.get("cosine", 0), h["event_node"]))
    return {"blockers": gaps, "hints": suggestions}


def verify_projection(graph, mapping):
    """Reject tampered/deleted edges before checking a persisted application."""
    bound = defaultdict(list)
    expected = defaultdict(list)
    for role, m in mapping.items():
        if m.activity:
            expected[m.activity, m.lifecycle.lower()].append(
                ("SUPPORTS" if m.approved else "CANDIDATE_FOR", "role:" + role)
            )
    for src, rel, dst in graph["edges"]:
        if rel in ("SUPPORTS", "CANDIDATE_FOR"):
            bound[src].append((rel, dst))
        if rel == "HAS_EVENT":
            node = graph["nodes"][dst]
            if "source_offer" in node:
                owner = graph["nodes"][src].get("offer_id")
                if node["source_offer"] != owner and not (
                    node["source_offer"] is None and owner and node.get("link_basis")
                ):
                    raise ValueError(f"Offer edge disagrees with source for {dst}")
    for key, node in graph["nodes"].items():
        if node["label"] == "Event":
            selector = node["activity"], node["lifecycle"].lower()
            if sorted(bound[key]) != sorted(expected[selector]):
                raise ValueError(f"Missing or duplicated event bindings: {key}")


def summary(row):
    """Keep a compact pointer to every witness, with the full record in the result JSONL."""
    return {
        "clause": row["clause"],
        "status": {
            "ORDER_SATISFIED": "SATISFIED",
            "ORDER_ALERT": "VIOLATION_ALERT",
            "OUT_OF_SCOPE": "NOT_APPLICABLE",
            "REVIEW": "REVIEW",
        }[row["status"]],
        "component": row["reference_component"],
        "reason": row["reason"],
        "evidence": [
            {k: fact[k] for k in ("event_node", "role", "time", "activity")}
            for fact in row["evidence"]
        ],
        "unassigned": [fact["event_node"] for fact in row["unassigned_evidence"]],
        "diagnostics": row["diagnostics"],
        "notice": row.get("review_notice"),
        "tasks": row["review_tasks"],
        "missing_evidence": row.get("missing_evidence", []),
        "quality_issues": row.get("quality_issues", []),
    }
