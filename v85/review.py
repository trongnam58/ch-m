"""Local graph retrieval and evidence routing. No remote model inside this module."""

from collections import defaultdict
from dataclasses import dataclass

from v5.graph import CREATE, check_link, key
from v5.symbolic import close_in_time
from v55 import policy
from v80.core import STABLE, Case
from v84.legal import reach, typed_edges
from v84.service import Scenario, Snapshot

from .patterns import GRID, checked

ACTIONS = {
    "coverage": "Xác nhận nhật ký bao phủ đủ phạm vi quy tắc",
    "call_log": "Kiểm tra bản ghi cuộc gọi hoàn thành trước lần xác minh",
    "dispatch": "Đối chiếu chứng từ gửi và thời điểm gửi đúng offer",
    "link_register": "Đối chiếu liên kết chấp nhận với sổ offer",
    "credit_register": "Xác minh điểm tín dụng trong sổ tín dụng",
    "application": "Kiểm tra yêu cầu gốc của khách hàng",
    "application_register": "Kiểm tra nguồn độc lập của số tiền yêu cầu",
    "cost_register": "Kiểm tra nguồn độc lập của chi phí hàng tháng",
    "offer_register": "Kiểm tra nguồn độc lập của số tiền chào",
}


def projection(case, code):
    """Retrieve only the local subgraph for the trigger and matching targets."""
    p = case.record["pending"].get(code)
    if not p or code not in GRID or p["state"] != "UNKNOWN":
        return None
    g = case.graph
    r = g.rules[code]
    tasks = p["tasks"]
    if any(t["source"] == "link_register" for t in tasks):
        shape = "accepted_link_needs_confirmation"
    elif code in {"R02", "R10"}:
        shape = "no_conflicting_pair"
    elif code == "R03":
        shape = "adjacent_pair"
    elif code == "R06":
        shape = "no_refusal_seen"
    elif code == "R17":
        shape = "score_not_confirmed"
    elif code == "R20":
        shape = "request_not_confirmed"
    else:
        first = [e for e in g.members(r.a) if not g.issue(e)]
        second = [e for e in g.members(r.b) if not g.issue(e)]
        witnesses = [(a, b) for a in first for b in second if close_in_time(a, b, r)]
        if code == "R04":
            shape = (
                "same_offer_pair"
                if any(a.eid == b.owner for a, b in witnesses)
                else "pair_unclear"
            )
        elif code in {"R11", "R22"}:
            shape = "cancellation_pair" if witnesses else "pair_unclear"
        elif code == "R12":
            gaps = [
                case.index[t["event"]]
                for t in tasks
                if t["source"] == "call_log" and t["event"] in case.index
            ]
            incomplete = any(
                e.time is not None
                and b.time is not None
                and e.life != "complete"
                and e.time < b.time
                for e in g.members(r.a)
                for b in gaps
            )
            shape = "incomplete_call_only" if incomplete else "no_prior_call"
        elif (
            code in {"R15", "R16"}
            and not witnesses
            and any(a.time < b.time for a in first for b in second)
        ):
            shape = "late_dispatch_gap"
        elif (
            code != "R15"
            and witnesses
            and all(
                (a.eid if a.act == CREATE else a.owner) != b.owner for a, b in witnesses
            )
        ):
            shape = "other_offer_only"
        else:
            shape = "missing_dispatch"
    if shape not in GRID[code]:
        return None
    return code, shape


def recorded_link(case, task):
    if task["source"] != "link_register" or task["action"] != "verify":
        return None
    e = case.index.get(task["event"])
    if (
        not e
        or e.act != "O_Accepted"
        or not e.owner
        or task["target"] != "link_" + e.uid
        or check_link(case.graph, e, e.owner, confirm=True)
    ):
        return None
    return e.eid, e.owner


def verify_proposal(case, code, proposal):
    """A routing hint cannot establish an independently witnessed fact."""
    item = checked(proposal)
    pending = case.record["pending"].get(code)
    if not pending:
        raise ValueError("Expected an unresolved rule")
    candidates = [t for t in pending["tasks"] if t["source"] == item["source"]]
    links = [x for t in candidates if (x := recorded_link(case, t))]
    asks_link = item["link"] == "recorded_acceptance"
    valid = bool(candidates) and (not asks_link or len(links) == 1)
    if item["source"] == "link_register" and (not asks_link or len(links) != 1):
        valid = False
    return {
        "source": item["source"] if valid else None,
        "link_for_review": bool(asks_link and valid),
        "high": valid and item["priority"] == "high",
        "blocked_claim": item["status"] != "UNKNOWN",
        "decision": case.record["decisions"][code],
    }


def tasks(case, operator):
    """Keep raw obligations within a single trust domain. Never merge by reason alone."""
    result = []
    for code, item in sorted(operator["rules"].items()):
        if not item["review_reasons"]:
            continue
        pending = case.record["pending"].get(code, {})
        full = pending.get("tasks", [])
        additions = [
            t
            for t in item["requests"]
            if t["action"] == "verify_independent_source"
            or (
                t["action"] == "review_scope_and_link"
                and t["source"] == "event_log"
                and t["target"] == code
            )
        ]

        def signature(t):
            return t["source"], t["action"], t["target"]

        # The operator already coalesces repeated triggers for one rule.
        # Reattach every anchor before grouping across different rules.
        attached = defaultdict(list)
        for task in [*full, *additions]:
            attached[signature(task)].append(task)
        if set(attached) != set(map(signature, item["requests"])):
            raise ValueError("Detached task")
        raw = []
        for request in item["requests"]:
            linked = attached[signature(request)]
            raw.append(
                dict(
                    linked[0],
                    anchors=[
                        t["anchor"] for t in linked if t.get("anchor") is not None
                    ],
                )
            )
        if not raw:
            raw = [{"source": "review_" + code, "action": "review", "target": code}]
        for i, t in enumerate(raw):
            # A dispatch request retains its trigger and window. A link lookup
            # can be shared only for the identical acceptance event and offer.
            edge = recorded_link(case, t)
            if edge:
                identity = ("link", t["source"], t["action"], t["target"], *edge)
            elif t["source"] == "dispatch" and t.get("event"):
                identity = (
                    "dispatch",
                    t["action"],
                    t["target"],
                    tuple(t["anchors"]),
                    t["window_days"],
                )
            else:
                identity = ("single", code, i)
            result.append(
                {
                    "task": key(case.graph.case, case.graph.revision, identity),
                    "code": code,
                    "source": t["source"],
                    "action": t["action"],
                    "target": t["target"],
                    "anchors": t.get("anchors", []),
                    "index": i + 1,
                }
            )
    return result


def group_tasks(entries):
    groups = defaultdict(list)
    for row in entries:
        groups[row["task"]].append(row)
    if sum(map(len, groups.values())) != len(entries) or any(
        len({(x["source"], x["action"], x["target"]) for x in members}) != 1
        for members in groups.values()
    ):
        raise ValueError("Unsafe review merge")
    return groups


def validate_case(rows, operator):
    c = Case(rows)
    if (
        operator["case_key"] != key(c.graph.case)
        or operator["revision"] != c.graph.revision
        or c.record["decisions"] != operator["decisions"]
        or operator["event_count"] != len(rows)
    ):
        raise ValueError("Mismatched case, graph or decisions")
    return c


@dataclass(frozen=True)
class Attestation:
    case: str
    revision: str
    register: str
    document: str
    rule: str
    event: str = ""
    owner: str = ""


def recheck(rows, documents, *, trusted):
    """Only a trusted local register adapter can accept a bound independent record."""
    c = Case(rows)
    scopes = set()
    links = {}
    for doc in documents:
        if (
            not isinstance(doc, Attestation)
            or not doc.document
            or doc.case != c.graph.case
            or doc.revision != c.graph.revision
            or doc.rule not in c.record["pending"]
            or trusted(doc) is not True
        ):
            raise ValueError("Unverified independent record")
        candidates = c.record["pending"][doc.rule]["tasks"]
        if (
            doc.register == "coverage"
            and not doc.event
            and not doc.owner
            and any(
                t["source"] == "coverage" and t["target"] == "case_scope_" + doc.rule
                for t in candidates
            )
        ):
            scopes.add(doc.rule)
        elif (
            doc.register == "link_register"
            and doc.event
            and doc.owner
            and any(recorded_link(c, t) == (doc.event, doc.owner) for t in candidates)
        ):
            links[doc.event] = doc.owner
        else:
            raise ValueError("Evidence scope mismatch")
    return policy.assess(rows, certified=scopes, links=links)["decisions"]


def counterfactual(rows, case):
    """Sensitivity only. Never exported as an observation or a new technical label."""
    scopes = set()
    links = {}
    for k, p in case.record["pending"].items():
        for t in p["tasks"]:
            if t["source"] == "coverage":
                scopes.add(k)
            edge = recorded_link(case, t)
            if edge:
                links[edge[0]] = edge[1]
    result = {}
    for name, coverage, link in (
        ("scope_only", scopes, {}),
        ("link_only", set(), links),
        ("both", scopes, links),
    ):
        simulated = policy.assess(rows, certified=coverage, links=link, queue=False)[
            "decisions"
        ]
        result[name] = {c for c in case.record["pending"] if simulated[c] in STABLE}
    return result


def cards(rows, operator, viewer, *, now, proposals=None):
    """Conservative internal audit view. Requires explicit full event and rule access."""
    if not operator or not rows:
        return []
    snap = Snapshot(Scenario(rows))
    if (
        viewer.mode != "permitted"
        or snap.eligible(viewer) != "P2"
        or not set(snap.case.graph.ids) <= viewer.grant.events
    ):
        return []
    codes = set(operator["rules"])
    if (
        codes != set(snap.case.graph.rules)
        or "activity" not in viewer.fields
        or not codes <= viewer.evidence
        or not all(viewer.valid(k, now) for k in codes)
    ):
        return []
    case = validate_case(rows, operator)
    out = []
    grouped = group_tasks(tasks(case, operator))
    remaining = defaultdict(int)
    for members in grouped.values():
        for k in {m["code"] for m in members}:
            remaining[k] += 1

    def priority(item):
        task, members = item
        codes = {m["code"] for m in members}
        return (
            -sum(operator["rules"][k]["screen"] for k in codes),
            min(remaining[k] for k in codes),
            key("BPIC85-lookup", operator["case_key"], task),
        )

    for _, members in sorted(grouped.items(), key=priority):
        items = sorted({t["code"] for t in members})
        source = members[0]["source"]
        flags = []
        for k in items:
            pair = projection(case, k)
            if pair and proposals and pair in proposals:
                v = verify_proposal(case, k, proposals[pair]["proposal"])
                if v["source"] == source:
                    flags.append(v)
        refs = {
            ref
            for k in items
            for ref in reach(case.graph.rules[k].clause, typed_edges(), "kg")
        }
        out.append(
            {
                "rules": items,
                "sources": sorted(refs),
                "action": ACTIONS.get(source, "Đối soát thủ công"),
                "steps": [
                    {"rule": m["code"], "request": m["index"], "anchors": m["anchors"]}
                    for m in members
                ],
                "proposed_by_model": bool(flags),
                "high": any(x["high"] for x in flags),
                "link_needs_confirmation": any(x["link_for_review"] for x in flags),
                "technical_only": True,
            }
        )
    return out
