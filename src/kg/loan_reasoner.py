"""Symbolic queries over BPIC2017 legal and application knowledge graphs."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import pandas as pd

ENGINE = "loan-kg-symbolic-v2"


def _score_pattern(witnesses):
    if not witnesses:
        return "no_earlier_creation"
    values = set()
    for record in witnesses:
        try:
            value = Decimal(str(record["raw_credit_score"]))
            if value.is_finite():
                values.add(
                    "positive" if value > 0 else "zero" if value == 0 else "negative"
                )
            else:
                values.add("unknown")
        except InvalidOperation:
            values.add("unknown")
    if "positive" in values:
        return "positive_recorded"
    if values == {"zero"}:
        return "only_zero_recorded"
    return "other_or_unresolved_score"


def _screen_at(trigger, creations):
    earlier, unresolved = [], []
    for creation in creations:
        if trigger["timestamp"] is None or creation["timestamp"] is None:
            unresolved.append(creation)
            continue
        a, b = pd.Timestamp(creation["timestamp"]), pd.Timestamp(trigger["timestamp"])
        if a < b:
            earlier.append(creation)
        elif a == b:
            unresolved.append(creation)
    pattern = _score_pattern(earlier)
    if unresolved and pattern != "positive_recorded":
        pattern = "order_unresolved"
    return {
        "pattern": pattern,
        "earlier_creations": earlier,
        "order_unresolved": unresolved,
    }


def creation_owner(raw, eid, known):
    if raw in known and eid in known and eid != raw:
        return None, "conflicting_identifiers"
    if raw in known:
        return raw, "OfferID"
    if raw is None and eid in known:
        return eid, "creation_EventID_equals_OfferID"
    return None, "unlinked"


def credit_edges(nodes, offers):
    """Construct a raw-identifier projection independently of manually reviewed legal links."""
    known = set(offers)
    for key, node in nodes.items():
        if node["label"] != "Event" or node["lifecycle"].lower() != "complete":
            continue
        if node["activity"] == "O_Create Offer":
            owner, basis = creation_owner(node["raw_offer_id"], node["event_id"], known)
            if owner is not None:
                yield ["offer:" + owner, "CREATED_BY", key, basis]
        if node["activity"] == "O_Accepted" and node["raw_offer_id"] in known:
            yield ["offer:" + node["raw_offer_id"], "ACCEPTED_AT", key, "OfferID"]


def credit_screening(graph, offers):
    """Read raw creation rows; compare case-wide and exact-offer witnesses at identical cutoffs."""
    available = graph.get("credit_screening_source") == "raw_event_fields_v1"
    result = {
        "available": available,
        "application_pending": [],
        "accepted_offers": {},
        "unlinked_acceptances": [],
    }
    if not available:
        return result
    known = set(offers)
    derived = list(credit_edges(graph["nodes"], offers))
    edges = graph.get("credit_edges", derived)
    if sorted(derived) != sorted(edges):
        raise ValueError("Credit links disagree with original identifiers")
    by_event = {edge[2]: edge for edge in edges}
    linked = defaultdict(list)
    creations, pending, accepted = [], [], []
    for key, node in graph["nodes"].items():
        if node["label"] != "Event" or node["lifecycle"].lower() != "complete":
            continue
        activity = node["activity"]
        if activity not in ("O_Create Offer", "A_Pending", "O_Accepted"):
            continue
        ref = {
            "event_node": key,
            "event_id": node["event_id"],
            "timestamp": node["timestamp"],
        }
        if activity == "A_Pending":
            pending.append(ref)
            continue
        raw = node["raw_offer_id"]
        if activity == "O_Accepted":
            ref["offer_id"] = raw
            if key in by_event:
                ref["credit_edge"] = by_event[key]
                accepted.append(ref)
            else:
                result["unlinked_acceptances"].append(ref)
            continue
        # In BPIC2017 the creation EventID itself can equal an observed OfferID.
        eid = node["event_id"]
        owner, basis = creation_owner(raw, eid, known)
        creations.append(
            dict(
                ref,
                offer_id=owner,
                link_basis=basis,
                raw_offer_id=raw,
                raw_credit_score=node["raw_credit_score"],
            )
        )
        if key in by_event:
            creations[-1]["credit_edge"] = by_event[key]
            linked[by_event[key][0]].append(creations[-1])
    for trigger in pending:
        result["application_pending"].append(
            {"trigger": trigger, **_screen_at(trigger, creations)}
        )
    for trigger in accepted:
        offer = trigger["offer_id"]
        own = _screen_at(trigger, linked[trigger["credit_edge"][0]])
        # Conflicting observations of the same offer require a source check.
        patterns = {_score_pattern([w]) for w in own["earlier_creations"]}
        if len(patterns) > 1:
            own["pattern"] = "other_or_unresolved_score"
        broad = _screen_at(trigger, creations)
        positives = [
            w
            for w in broad["earlier_creations"]
            if _score_pattern([w]) == "positive_recorded"
        ]
        other_only = bool(positives) and all(
            w["offer_id"] is not None and w["offer_id"] != offer for w in positives
        )
        question = {
            "positive_recorded": "Đối chiếu ngày đánh giá trên chứng từ với thời điểm giao kết của offer.",
            "only_zero_recorded": "Điểm 0 có ý nghĩa gì và có quyết định đánh giá nào trước khi giao kết offer này?",
            "other_or_unresolved_score": "Xác minh giá trị điểm tại nguồn và quyết định đánh giá của offer.",
            "no_earlier_creation": "Tìm bản ghi tạo offer và chứng từ đánh giá có thời điểm xác nhận.",
            "order_unresolved": "Đối chiếu thời điểm của hai sự kiện bằng chứng từ cho đúng offer.",
        }[own["pattern"]]
        result["accepted_offers"].setdefault(offer, []).append(
            {
                "trigger": trigger,
                "application_screen": broad,
                "offer_screen": own,
                "positive_witnesses_only_on_other_offers": other_only,
                "review_question": question,
            }
        )
    return result


OFFER_MAIL = "O_Sent (mail and online)"
OFFER_ONLINE = "O_Sent (online only)"
OFFER_WORKFLOW_RULES = ("R04_offer", "R05_mail", "R05_either", "R07_mail", "R07_either")


def offer_workflow(graph, offers):
    """Check recorded ordering on each raw-ID-linked, complete O_ event projection."""
    if graph.get("offer_workflow_source") != "raw_offer_events_v1":
        return None
    traces = {offer: [] for offer in offers}
    unlinked = []
    for key, node in graph["nodes"].items():
        act = node.get("activity", "")
        if (
            node["label"] != "Event"
            or not act.startswith("O_")
            or node["lifecycle"].lower() != "complete"
        ):
            continue
        owner = node["raw_offer_id"]
        basis = "OfferID"
        if act == "O_Create Offer":
            owner, basis = creation_owner(owner, node["event_id"], traces)
        event = {
            "event_node": key,
            "event_id": node["event_id"],
            "activity": act,
            "timestamp": node["timestamp"],
            "offer_id": owner,
            "link_basis": basis if owner else "unlinked",
        }
        if owner in traces:
            traces[owner].append((pd.Timestamp(node["timestamp"]), event))
        else:
            event["link_basis"] = basis if act == "O_Create Offer" else "unlinked"
            unlinked.append(event)
    results = {}
    for offer, trace in traces.items():
        checks = {rule: [] for rule in OFFER_WORKFLOW_RULES}
        for stamp, trigger in trace:
            activity = trigger["activity"]
            if activity not in ("O_Created", "O_Accepted"):
                continue
            if activity == "O_Created":
                others = [(t, e) for t, e in trace if e is not trigger]
                previous = [(t, e) for t, e in others if t < stamp]
                last = max((t for t, _ in previous), default=None)
                neighbors = [e for t, e in previous if t == last]
                ambiguous = [e for t, e in others if pd.isna(t) or t == stamp]
                if pd.isna(stamp) or ambiguous or len(neighbors) > 1:
                    state = "order_unresolved"
                elif neighbors and neighbors[0]["activity"] == "O_Create Offer":
                    state = "observed"
                else:
                    state = "no_matching_predecessor"
                checks["R04_offer"].append(
                    {
                        "trigger": trigger,
                        "state": state,
                        "witnesses": neighbors + ambiguous,
                    }
                )

            prefix = "R05" if activity == "O_Created" else "R07"
            for suffix, channels in (
                ("mail", (OFFER_MAIL,)),
                ("either", (OFFER_MAIL, OFFER_ONLINE)),
            ):
                targets = [(t, e) for t, e in trace if e["activity"] in channels]
                matches = [
                    e
                    for t, e in targets
                    if (t > stamp if activity == "O_Created" else t < stamp)
                ]
                ties = [
                    e for t, e in targets if pd.isna(t) or t == stamp or pd.isna(stamp)
                ]
                if matches:
                    state = "observed"
                elif ties or pd.isna(stamp):
                    state = "order_unresolved"
                else:
                    state = "no_linked_witness"
                checks[f"{prefix}_{suffix}"].append(
                    {"trigger": trigger, "state": state, "witnesses": matches or ties}
                )
        results[offer] = checks
    return {"offers": results, "unlinked": unlinked}


def rule_graph(rules):
    """Overlay rule and role nodes on the legal KG using its existing clause IDs."""
    nodes, edges = {}, []
    for rule in rules:
        clause = rule["clause"]
        rid = "rule:" + clause
        nodes[clause] = {"label": "PolicyReference", "policy_node": clause}
        nodes[rid] = {
            "label": "Rule",
            "kind": rule["kind"],
            "quote": rule["quote"],
            "source_span": rule["source_span"],
            "mappings": rule["mappings"],
        }
        edges.append([rid, "GROUNDED_IN", clause])
        relations = (
            ("PREREQUISITE", "TRIGGER")
            if rule["kind"] == "precedence"
            else ("USES_ROLE",) * len(rule["roles"])
        )
        for role, relation in zip(rule["roles"], relations, strict=True):
            role_id = "role:" + role
            nodes[role_id] = {"label": "EvidenceRole", "name": role}
            edges.append([rid, relation, role_id])
    return {"nodes": nodes, "edges": edges}


def executable_rules(graph):
    """Read the clause and role bindings from the validated rule overlay."""
    arcs = defaultdict(lambda: defaultdict(list))
    for source, relation, target in graph["edges"]:
        arcs[source][relation].append(target)
    for rid, node in graph["nodes"].items():
        if node["label"] != "Rule":
            continue
        links = arcs[rid]
        (clause,) = links["GROUNDED_IN"]
        role_nodes = (
            links["PREREQUISITE"] + links["TRIGGER"]
            if node["kind"] == "precedence"
            else links["USES_ROLE"]
        )
        yield {
            "clause": clause,
            "kind": node["kind"],
            "roles": [graph["nodes"][r]["name"] for r in role_nodes],
            "mappings": node["mappings"],
            "quote": node["quote"],
            "source_span": node["source_span"],
        }


def query_context(graph, profiles):
    """Join HAS_OFFER, HAS_EVENT and role edges within this application."""
    nodes = graph["nodes"]
    if (
        nodes.get("case", {}).get("case_id") != graph["case_id"]
        or nodes["case"]["label"] != "Application"
    ):
        raise ValueError("Invalid application root in evidence graph")
    offers, owners, bindings = {}, {}, defaultdict(list)
    for source, relation, target in graph["edges"]:
        if source not in nodes or target not in nodes:
            raise ValueError("Dangling evidence graph edge")
        if (
            relation == "HAS_OFFER"
            and source == "case"
            and nodes[target]["label"] == "Offer"
        ):
            offers[target] = nodes[target]["offer_id"]
        elif (
            relation == "HAS_EVENT"
            and nodes[source]["label"] in ("Offer", "Application")
            and nodes[target]["label"] == "Event"
        ):
            if target in owners:
                raise ValueError(f"Event has multiple owners: {target}")
            owners[target] = source
        elif (
            relation in ("SUPPORTS", "CANDIDATE_FOR")
            and nodes[source]["label"] == "Event"
            and nodes[target]["label"] == "EvidenceRole"
        ):
            bindings[source].append((target, relation))
        else:
            raise ValueError(f"Unknown evidence edge: {relation}")
    if {key for key, node in nodes.items() if node["label"] == "Event"} != set(owners):
        raise ValueError("Event has no owner in evidence graph")
    if {key for key, node in nodes.items() if node["label"] == "Offer"} != set(offers):
        raise ValueError("Offer is disconnected from application")
    configured = profiles["configured"]
    projected = {name: defaultdict(list) for name in profiles}
    selectors = defaultdict(list)
    inherited = defaultdict(list)
    for name, profile in profiles.items():
        for role, mapping in profile.items():
            if mapping == configured[role]:
                inherited[role].append(name)
            elif mapping.activity:
                selectors[(mapping.activity, mapping.lifecycle.lower())].append(
                    (name, role)
                )
    for event, owner in owners.items():
        offer = None if owner == "case" else offers[owner]
        props = nodes[event]
        selector = props["activity"], props["lifecycle"].lower()
        matches = []
        for role_node, relation in bindings[event]:
            role = role_node.removeprefix("role:")
            mapping = configured[role]
            if (
                nodes[role_node]["mapping"] != mapping.model_dump()
                or selector != (mapping.activity, mapping.lifecycle.lower())
                or (relation == "SUPPORTS") != mapping.approved
            ):
                raise ValueError(
                    f"Role assertion disagrees with evidence mapping: {role_node}"
                )
            matches.extend(
                (name, role, relation, "context") for name in inherited[role]
            )
        matches.extend(
            (name, role, "CANDIDATE_FOR", "proposed_mapping")
            for name, role in selectors[selector]
        )
        for name, role, relation, origin in matches:
            projected[name][offer].append(
                {
                    "role": role,
                    "event_id": props["event_id"],
                    "event_node": event,
                    "document_basis": props["document_basis"],
                    "activity": props["activity"],
                    "lifecycle": props["lifecycle"],
                    "time": props["timestamp"],
                    "offer": offer,
                    "link_basis": props["link_basis"],
                    "graph_path": (
                        [["case", "HAS_OFFER", owner]] if offer is not None else []
                    )
                    + [[owner, "HAS_EVENT", event], [event, relation, "role:" + role]],
                    "role_edge_source": origin,
                }
            )
    return graph["case_id"], sorted(offers.values()), projected


def evidence_result(
    rule, evidence, unlinked, mapping, applicable=None, observed_until=None
):
    """Interpret a formal verdict only under explicit evidence and scope assumptions."""
    roles = rule["roles"]
    facts = [f for f in evidence if f["role"] in roles]
    unassigned = [f for f in unlinked if f["role"] in roles]
    result = {
        "clause": rule["clause"],
        "status": "REVIEW",
        "reason": "",
        "rule_state": None,
        "scope": applicable,
        "evidence": facts,
        "unassigned_evidence": unassigned,
    }
    if applicable is not None and not applicable["applicable"]:
        return dict(result, status="OUT_OF_SCOPE", reason="reviewed_scope_exclusion")
    if rule["kind"] == "unobservable":
        return dict(result, reason="no_supported_rule")
    if any(not f.get("time") or not f.get("event_id") for f in facts + unassigned):
        return dict(result, reason="missing_event_identity_or_time")
    if rule["kind"] == "right":
        missing = [r for r in roles if not any(f["role"] == r for f in facts)]
        result.update(
            reason="right_requires_external_evidence_and_applicable_deadline",
            unobserved_roles=missing,
            nominal_window_end=None,
            window_censored=None,
            dispatch_timing=None,
        )
        if rule["clause"] == "Art14(1)" and {
            "agreement_concluded",
            "terms_received",
        }.issubset(roles):
            dates = [
                {
                    pd.Timestamp(f["time"]).tz_convert("Europe/Amsterdam").date()
                    for f in facts
                    if f["role"] == r
                }
                for r in ("agreement_concluded", "terms_received")
            ]
            if (
                all(len(values) == 1 for values in dates)
                and not any(
                    f["role"] in ("agreement_concluded", "terms_received")
                    for f in unassigned
                )
                and all(
                    mapping[r].approved and rule["mappings"][r] == mapping[r].activity
                    for r in ("agreement_concluded", "terms_received")
                )
            ):
                start = max(next(iter(values)) for values in dates)
                end = start + timedelta(days=14)
                result["nominal_window_start"] = start.isoformat()
                result["nominal_window_end"] = end.isoformat()
                dispatch = "withdrawal_dispatched"
                if (
                    dispatch in roles
                    and mapping[dispatch].approved
                    and rule["mappings"][dispatch] == mapping[dispatch].activity
                    and not any(f["role"] == dispatch for f in unassigned)
                ):
                    # Each notice is a dated observation, including multiple notices on one offer.
                    result["dispatch_timing"] = []
                    for fact in facts:
                        if fact["role"] == dispatch:
                            day = (
                                pd.Timestamp(fact["time"])
                                .tz_convert("Europe/Amsterdam")
                                .date()
                            )
                            position = (
                                "before_start"
                                if day < start
                                else "after_end"
                                if day > end
                                else "within_window"
                            )
                            result["dispatch_timing"].append(
                                {
                                    "event_node": fact["event_node"],
                                    "date": day.isoformat(),
                                    "position": position,
                                }
                            )
                if observed_until is not None:
                    result["window_censored"] = (
                        observed_until.tz_convert("Europe/Amsterdam").date() <= end
                    )
        return result
    first, second = roles
    if any(
        rule["mappings"][r] is None or rule["mappings"][r] != mapping[r].activity
        for r in roles
    ):
        return dict(result, reason="unmapped_or_disputed_activity")
    if (
        mapping[first].activity == mapping[second].activity
        and mapping[first].lifecycle.lower() == mapping[second].lifecycle.lower()
    ):
        return dict(result, reason="indistinguishable_evidence")
    triggers = [pd.Timestamp(f["time"]) for f in facts if f["role"] == second]
    priors = [pd.Timestamp(f["time"]) for f in facts if f["role"] == first]
    if rule.get("single_trigger") and (len(triggers) > 1 or len(priors) > 1):
        return dict(result, reason="match_evidence_to_individual_change")
    if not triggers:
        return dict(result, reason="trigger_not_observed_on_this_offer")
    earliest_trigger = min(triggers)
    earliest_prior = min(priors, default=None)
    if earliest_prior is None:
        relation = "prerequisite_not_observed"
    elif earliest_prior == earliest_trigger:
        relation = "simultaneous"
    elif earliest_prior < earliest_trigger:
        relation = "prerequisite_before_trigger"
    else:
        relation = "prerequisite_after_trigger"
    earliest = {first: earliest_prior, second: earliest_trigger}
    result["order_witness"] = {
        "relation": relation,
        "events": [f for f in facts if pd.Timestamp(f["time"]) == earliest[f["role"]]],
    }
    if relation == "simultaneous":
        return dict(result, reason="ordering_ambiguous_equal_timestamps")
    # For every trigger there must be a strictly earlier prerequisite on the same offer.
    # For this unbounded predicate the earliest trigger is the decisive witness.
    state = "Satisfied" if relation == "prerequisite_before_trigger" else "Violated"
    result.update(rule_state=state, symbolic_predicate="strict_precedence")
    if unassigned:
        return dict(result, reason="relevant_evidence_without_offer_id")
    if not all(mapping[r].approved for r in roles):
        return dict(result, reason="candidate_mapping_requires_review")
    if applicable is None:
        return dict(result, reason="legal_scope_not_confirmed")
    if not mapping[second].complete_history or (
        state == "Violated" and not mapping[first].complete_history
    ):
        return dict(result, reason="incomplete_event_coverage")
    return dict(
        result,
        status="ORDER_ALERT" if state == "Violated" else "ORDER_SATISFIED",
        reason="observed_order_under_reviewed_mapping",
    )


def assess_offer(rule, offer, profiles, contexts, scope, cutoff):
    clause, roles = rule["clause"], rule["roles"]

    def evaluate(candidate, profile):
        facts = contexts[profile]
        return evidence_result(
            candidate,
            facts.get(offer, []) if offer else [],
            facts.get(None, []),
            profiles[profile],
            scope,
            cutoff,
        )

    result = evaluate(rule, "configured")
    if clause not in profiles:
        return result
    interpretations = {}
    for label, profile in (("configured", "configured"), ("proposed", clause)):
        mapping = profiles[profile]
        aligned = dict(rule, mappings={r: mapping[r].activity for r in roles})
        observation = evaluate(aligned, profile)
        interpretations[label] = {
            "mappings": {r: mapping[r].model_dump() for r in roles},
            "rule_state": observation["rule_state"],
            "reason": observation["reason"],
            "evidence": observation["evidence"],
            "unassigned_evidence": observation["unassigned_evidence"],
            "order_witness": observation.get("order_witness"),
        }
    a, b = (interpretations[k]["rule_state"] for k in ("configured", "proposed"))
    result["mapping_comparison"] = {
        "interpretations": interpretations,
        "order_flipped": (a != b) if a is not None and b is not None else None,
    }
    return result
