"""Private register boundary. Never deserialize evidence or trust decisions from a viewer."""

from collections import defaultdict
from dataclasses import dataclass

from v5.graph import CREATE, ONLINE, SENT
from v55 import policy
from v80.core import Case
from v85.review import recorded_link


@dataclass(frozen=True)
class Receipt:
    case: str
    revision: str
    issuer: str
    document: str
    purpose: str
    rules: frozenset[str]
    register: str
    valid_from: int
    valid_until: int
    event: str = ""
    owner: str = ""
    interval_ns: tuple[int, int] = ()


def valid(receipt, case, now, trusted):
    """A trusted adapter independently authenticates all fields and checks revocation."""
    return (
        type(receipt) is Receipt
        and type(now) is int
        and receipt.case == case.graph.case
        and receipt.revision == case.graph.revision
        and receipt.purpose == "audit"
        and type(receipt.rules) is frozenset
        and bool(receipt.rules)
        and receipt.rules <= case.record["pending"].keys()
        and all(
            type(x) is str and x.strip() for x in (receipt.document, receipt.issuer)
        )
        and type(receipt.valid_from) is int
        and type(receipt.valid_until) is int
        and receipt.valid_from <= now < receipt.valid_until
        and type(receipt.interval_ns) is tuple
        and all(type(x) is int for x in receipt.interval_ns)
        and type(receipt.event) is str
        and type(receipt.owner) is str
        and trusted(receipt) is True
    )


def call_window(case, task):
    """Only an unambiguous gap before one specific validation can be certified."""
    g = case.graph
    anchor = case.index.get(task["event"])
    if (
        task["source"] != "call_log"
        or task["action"] != "supplement"
        or not anchor
        or not anchor.eid
        or anchor.act != g.rules["R12"].b
        or g.issue(anchor)
        or not case.record["pending"]["R12"]["trace_flag"]
    ):
        return None
    floor = policy.call_floor(g, anchor)
    if floor is None or floor >= anchor.time:
        return None
    for e in g.events:
        if e.act in {SENT, ONLINE} and not policy.valid_dispatch(g, e):
            return None
        if e.act in {policy.APP, CREATE, g.rules["R12"].a, anchor.act} and g.issue(e):
            return None
        if (
            e.act == g.rules["R12"].a
            and floor <= e.time <= anchor.time
            and e.life not in {"schedule", "start", "resume", "suspend", "ate_abort"}
        ):
            return None
    return anchor.eid, (floor, anchor.time)


def recheck(rows, receipts, *, now, trusted):
    """Return private per-rule decisions. An empty or unavailable register proves nothing."""
    case = Case(rows)
    pending = case.record["pending"]
    decisions = case.record["decisions"].copy()
    groups = defaultdict(list)
    seen = set()
    for r in receipts:
        if not valid(r, case, now, trusted) or (r.issuer, r.document) in seen:
            raise ValueError("Invalid, stale or duplicate register evidence")
        seen.add((r.issuer, r.document))
        for k in r.rules:
            groups[k].append(r)
    applied = {}
    for k, documents in sorted(groups.items()):
        if decisions[k] != policy.UNK:
            raise ValueError("Only an unresolved rule can be reconsidered")
        tasks = pending[k]["tasks"]
        links = {}
        certify = False
        absence = False
        for r in documents:
            if (
                r.register == "coverage"
                and not r.event
                and not r.owner
                and not r.interval_ns
                and k in policy.CERTIFIABLE
                and any(
                    t["source"] == "coverage" and t["target"] == "case_scope_" + k
                    for t in tasks
                )
            ):
                certify = True
            elif (
                r.register == "link_register"
                and r.event
                and r.owner
                and not r.interval_ns
                and any(recorded_link(case, t) == (r.event, r.owner) for t in tasks)
            ):
                links[r.event] = r.owner
            elif (
                k == "R12"
                and r.register == "complete_call_absence"
                and not r.owner
                and any(call_window(case, t) == (r.event, r.interval_ns) for t in tasks)
            ):
                # This register attests exhaustive call history, the specific gap
                # and the absence of an applicable exception. A failed search is insufficient.
                absence = True
            else:
                raise ValueError("Receipt does not match the rule, target or window")
        # A link changes the whole graph in v5.5. Discard every other rule's result.
        decisions[k] = (
            policy.NO
            if absence
            else policy.assess(
                rows, certified={k} if certify else (), links=links, queue=False
            )["decisions"][k]
        )
        applied[k] = [(r.issuer, r.document) for r in documents]
    return {"decisions": decisions, "applied": applied, "legal_verdict": None}
