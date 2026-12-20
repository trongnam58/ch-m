"""Scope each claim to evidence actually available in a single visible KG.

The policy can prove individual observed activations. It never issues a legal
verdict or infers the absence of omitted events from an incomplete export.
"""

from v5.evidence import plan
from v5.graph import (
    CREATE,
    CREATED,
    DAY,
    LINKABLE,
    TERMINAL,
    Graph,
    check_link,
    identifier,
    key,
)
from v5.reconciliation import reconcile
from v5.symbolic import evaluate, guard, identity_issue, proof, summary
from v52.controls import NO, OFF, UNK, YES, visible
from v401 import CODES

# A missing activation can change global compliance even with a valid local pair.
# Only the existential R20 is global on a single positive observation. The
# frozen R21 reference aggregates *all recorded creations*, not any one cost.
FAMILY = {
    "R01": "ordered_pair",
    "R02": "absence",
    "R03": "adjacency",
    "R04": "adjacency",
    "R05": "same_offer",
    "R06": "absence",
    "R07": "same_offer",
    "R08": "ordered_pair",
    "R09": "same_offer",
    "R10": "absence",
    "R11": "open_inventory",
    "R12": "completed_contact",
    "R13": "conditional_pair",
    "R14": "accepted_offer",
    "R15": "deadline",
    "R16": "offer_deadline",
    "R17": "accepted_offer",
    "R18": "same_offer",
    "R19": "accepted_offer",
    "R20": "existence",
    "R21": "recorded_costs",
    "R22": "open_inventory",
}
PAIRS = {"ordered_pair", "conditional_pair", "completed_contact", "deadline"}
LINKS = {"same_offer", "accepted_offer", "offer_deadline"}
CLOSED = {"absence", "adjacency", "open_inventory"}
CLAIMS = {YES, NO}


def cost_anchors(g, blocked):
    """MonthlyCost is intrinsic to a creation. A clock is not its evidence."""
    rule = g.rules["R21"]
    for e in g.members(CREATE):
        bad = identity_issue(g, e)
        if identifier(e.values.get("OfferID")) not in (None, e.eid):
            bad = "conflict_origin"
        if ("field", e.uid, rule.guard[0]) in blocked:
            bad = "conflict_cost"
        ok = guard(e, rule)
        if bad or ok is None:
            state = "CONFLICT" if bad and bad.startswith("conflict") else UNK
            yield proof(g, rule, e, state, bad or "missing_MonthlyCost", owner=e.eid)
        else:
            yield proof(
                g,
                rule,
                e,
                YES if ok else NO,
                "positive_cost" if ok else "failed_MonthlyCost",
                owner=e.eid,
                explicit=True,
            )


def path_problem(g, index, rule, a):
    """Recheck the actual path. No ranking score, gold or fault ID is available."""
    family = FAMILY[rule.key]
    if a["requires_link_check"]:
        return "link_register"
    if a["observed"] not in CLAIMS:
        return None
    path = [index[uid] for uid in a["citations"]]
    if not path or any(identity_issue(g, e) for e in path):
        return "event_audit"
    if family in PAIRS | LINKS:
        if len(path) < 2 or any(e.time is None for e in path):
            return "chronology"
        left, right = path[:2]
        if rule.template.endswith("Precedence"):
            left, right = right, left
        if left.time >= right.time:
            return "chronology"
        if rule.days is not None and right.time - left.time > rule.days * DAY:
            return "chronology"
    if family in LINKS:
        owner = a["owner"]
        origin = g.origin(owner)
        if origin is None or origin not in path or g.issue(origin):
            return "link_register"
        for e in path:
            if e.act in LINKABLE and (
                e.owner != owner or check_link(g, e, owner, confirm=True)
            ):
                return "link_register"
    return None


def inventory_gap(g, rule):
    """Detect missing possible activations without consulting a clean trace."""
    if FAMILY[rule.key] not in LINKS:
        return None
    # A surviving child of a deleted creation can conceal a second obligation.
    for event in g.events:
        if event.act in LINKABLE and g.origin(event.owner) is None:
            return "orphan_offer", event
    trigger = rule.b if rule.template.endswith("Precedence") else rule.a
    if trigger not in TERMINAL and trigger != CREATED:
        return None
    # A terminal trigger may be absent because another terminal was recorded.
    # A missing stage is a review request, never evidence of a violation.
    stages = TERMINAL if trigger in TERMINAL else {CREATED}
    for origin in g.members(CREATE):
        hits = [e for e in g.offers.get(origin.eid, ()) if e.act in stages]
        if len(hits) != 1 or g.issue(hits[0], True):
            return (
                "unresolved_terminal" if trigger in TERMINAL else "missing_created",
                origin,
            )
    return None


def decide(g, panel, blocked):
    index = {e.uid: e for e in g.events}
    decisions, queue, explanations = {}, {}, {}
    for code in CODES:
        item = panel[code]
        family = FAMILY[code]
        anchors = item["anchors"]
        if code == "R21":
            anchors = list(cost_anchors(g, blocked))
        states, pending, reasons = [], [], set()
        for a in anchors:
            state = a["observed"]
            issue = path_problem(g, index, g.rules[code], a)
            needs = set(a["requests"])
            if state == "CONFLICT":
                needs.add("conflict")
            elif issue:
                state = UNK
                needs.add(issue)
            elif state == YES and family in CLOSED:
                state = UNK
                needs.add("log_coverage")
            if state in {UNK, "CONFLICT"}:
                if family in CLOSED:
                    needs.add("log_coverage")
                reasons.add(a["reason"] if not issue else issue)
                pending.append(dict(a, requests=sorted(needs or {"event_audit"})))
            states.append(state)
        local = result = summary(states)
        gap = inventory_gap(g, g.rules[code]) if result == YES else None
        if gap:
            reason, event = gap
            reasons.add(reason)
            pending.append(
                {
                    "anchor": event.uid,
                    "owner": event.owner,
                    "requests": [
                        "link_register" if reason == "orphan_offer" else "log_coverage"
                    ],
                }
            )
            result = UNK
        if result in {UNK, "CONFLICT"}:
            queue[code] = {"anchors": pending}
        decisions[code] = result
        scope = (
            "review"
            if result in {UNK, "CONFLICT"}
            else "inactive"
            if result == OFF
            else "explicit_counterexample"
            if result == NO
            else "existential_witness"
            if family == "existence"
            else "recorded_activations"
        )
        explanations[code] = {
            "family": family,
            "scope": scope,
            "before_inventory_check": local,
            "gap_event": gap[1].uid if gap else None,
            "reasons": sorted(reasons) if scope == "review" else [],
            "proofs": [a["proof_sha256"] for a in anchors],
            "citations": [a["citations"] for a in anchors],
            "observed": item["observed"],
            "strict_v52": item["supported"],
        }
    return decisions, explanations, plan(queue)


def assess(rows):
    if not rows:
        return {
            "decisions": dict.fromkeys(CODES, OFF),
            "details": {},
            "review": plan({}),
            "legal_verdict": None,
            "case_flags": ["empty_trace"],
            "event_index": {},
        }
    g = Graph.build(visible(rows), key("blind-view"))
    blocked, _ = reconcile(g, None)
    panel = evaluate(g, blocked=blocked)
    decisions, details, review = decide(g, panel, blocked)
    return {
        "decisions": decisions,
        "details": details,
        "review": review,
        "case_flags": [],
        "event_index": {
            e.uid: {"activity": e.act, "visible_row": e.pos + 1} for e in g.events
        },
        "legal_verdict": None,
    }
