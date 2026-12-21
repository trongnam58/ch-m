"""Purpose-bound, per-rule requests. No receipt can grant itself trust."""

from collections import defaultdict
from dataclasses import dataclass

from v5.graph import CREATE, INCOMPLETE, ONLINE, SENT
from v55 import policy
from v83.semantics import _stamp
from v85 import review

from .hypotheses import candidates
from .integrity import BINARY

SCOPE = {
    "R02": "terminal_history",
    "R03": "ordered_intervals",
    "R04": "ordered_intervals",
    "R10": "terminal_history",
    "R11": "cancellation_inventory",
    "R22": "cancellation_inventory",
}


@dataclass(frozen=True)
class Request:
    case: str
    revision: str
    rule: str
    kind: str
    # Ordered event identifiers and UTC nanoseconds. Endpoints are exact.
    points: tuple[tuple[str, int], ...]
    owner: str = ""
    purpose: str = "audit"


@dataclass(frozen=True)
class Receipt:
    request: Request
    issuer: str
    document: str
    valid_from: int
    valid_until: int


def request(c, code, kind, events, owner=""):
    g = c.graph
    if not events or any(
        not e
        or not e.eid
        or e.time is None
        or g.one(e.eid) is not e
        or _stamp(e.values.get("time:timestamp")) != e.time
        for e in events
    ):
        return None
    return Request(
        g.case, g.revision, code, kind, tuple((e.eid, e.time) for e in events), owner
    )


def call_request(c, t):
    """Ask for a complete negative history from application opening through validation.

    The first visible dispatch can move after deletion. Never use it as a
    certified lower bound. An observed completion in the wider interval blocks.
    """
    g = c.graph
    anchor = c.index.get(t.get("event"))
    rule = g.rules["R12"]
    if (
        t["source"] != "call_log"
        or t["action"] != "supplement"
        or not anchor
        or anchor.act != rule.b
        or g.issue(anchor)
        or not c.record["pending"]["R12"]["trace_flag"]
        or policy.call_floor(g, anchor) is None
    ):
        return None
    root = g.members(policy.APP)[0]
    for e in g.events:
        if e.act in {SENT, ONLINE} and not policy.valid_dispatch(g, e):
            return None
        if e.act in {policy.APP, CREATE, rule.b} and g.issue(e):
            return None
        if e.act != rule.a:
            continue
        issue = g.issue(e)
        if issue and not (issue == "missing_completion" and e.life in INCOMPLETE):
            return None
        if e.life == "complete" and root.time <= e.time <= anchor.time:
            return None
    return request(c, "R12", "no_completed_call_since_opening", (root, anchor))


def intervals(c, k):
    """Return every ordered pair, not just the earliest matching activation."""
    g = c.graph
    rule = g.rules[k]
    reverse = k == "R04"
    points = []
    seq = list(g.events)
    for i, e in enumerate(seq):
        if e.act != (rule.b if reverse else rule.a):
            continue
        start = i - 1 if reverse else i
        if start < 0 or start + 1 >= len(seq):
            return ()
        left, right = seq[start : start + 2]
        if left.act != rule.a or right.act != rule.b or g.issue(left) or g.issue(right):
            return ()
        if left.time >= right.time or (reverse and right.owner != left.eid):
            return ()
        points.extend((left, right))
    return points


def requests(c):
    """The custodian must verify the exact completeness statement, not just this ID list."""
    result = []
    proposed = candidates(c)
    g = c.graph
    for k, p in c.record["pending"].items():
        if p["state"] != policy.UNK:
            continue
        for t in p["tasks"]:
            if (
                k in SCOPE
                and t["source"] == "coverage"
                and t["target"] == "case_scope_" + k
            ):
                r = g.rules[k]
                if k in {"R03", "R04"}:
                    points = intervals(c, k)
                else:
                    points = [
                        e for e in g.events if e.act in {r.a, r.b, policy.APP, CREATE}
                    ]
                result.append(request(c, k, SCOPE[k], points))
            elif k == "R12" and t["source"] == "call_log":
                result.append(call_request(c, t))
            elif k != "R06" and (edge := review.recorded_link(c, t)):
                result.append(
                    request(
                        c, k, "link_register", (g.one(edge[0]), g.one(edge[1])), edge[1]
                    )
                )
        if k in proposed:
            kind = (
                "positive_candidate_inventory"
                if k == "R14"
                else "complete_dispatch_inventory"
            )
            points = [e for e in g.events if e.act.startswith(("O_", "A_"))]
            result.append(request(c, k, kind, points))
    return tuple(dict.fromkeys(r for r in result if r is not None)), proposed


def verify(docs, options, *, now, trusted):
    grouped = defaultdict(list)
    used = set()
    for doc in docs:
        if (
            type(doc) is not Receipt
            or type(doc.request) is not Request
            or doc.request not in options
            or doc.request.purpose != "audit"
            or any(type(t) is not int for _, t in doc.request.points)
            or doc.request in [d.request for d in grouped[doc.request.rule]]
            or not all(type(x) is str and x.strip() for x in (doc.issuer, doc.document))
            or (doc.issuer, doc.document, doc.request.rule) in used
            or type(doc.valid_from) is not int
            or type(doc.valid_until) is not int
            or type(now) is not int
            or not doc.valid_from <= now < doc.valid_until
            or not callable(trusted)
            or trusted(doc) is not True
        ):
            raise ValueError("Invalid scope, issuer, document or time")
        used.add((doc.issuer, doc.document, doc.request.rule))
        grouped[doc.request.rule].append(doc)
    return grouped


def decide(rows, c, docs, *, now, trusted):
    options, proposals = requests(c)
    approved = verify(docs, options, now=now, trusted=trusted)
    decisions = c.record["decisions"].copy()
    details = c.record["details"].copy()
    conditional = {}
    for k, records in approved.items():
        kinds = {d.request.kind for d in records}
        links = {
            d.request.points[0][0]: d.request.owner
            for d in records
            if d.request.kind == "link_register"
        }
        certified = {k} if SCOPE.get(k) in kinds else set()
        if certified or links:
            updated = policy.assess(rows, links=links, certified=certified, queue=False)
            decisions[k] = updated["decisions"][k]
            details[k] = updated["details"][k]
        if "no_completed_call_since_opening" in kinds:
            decisions[k] = policy.NO
        if kinds & {"positive_candidate_inventory", "complete_dispatch_inventory"}:
            label = proposals[k][0]
            if decisions[k] in BINARY and decisions[k] != label:
                raise ValueError("Conflicting substantiated evidence")
            if k == "R14" and decisions[k] not in BINARY:
                # A sign is not an identified financial observation.
                conditional[k] = label
            else:
                decisions[k] = label
    return {
        "decisions": decisions,
        "details": details,
        "property_only": conditional,
        "requests": options,
        "proposals": proposals,
        "approved": dict(approved),
        "legal_verdict": None,
    }
