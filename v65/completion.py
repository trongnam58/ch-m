"""Exact optimization over a server-approved pool, with a single per-case budget.

Server-private intermediate sets are never returned to the viewer. Alternatives
for each trigger are disjunctive. Every trigger of a rule must be satisfied.
"""
from dataclasses import dataclass, replace

from v60 import RULES
from v60.policy import Grant
from v62.allocation import dimensions, minimal
from v62.proof import check_paths, covers


@dataclass(frozen=True)
class Approval:
    """Current trusted policy input, never constructed from questions or a model."""
    subject: str
    revision: str
    base: Grant
    pool: frozenset
    budget: int


def extend(states,groups,visible,pool,limit):
    for group in groups:
        alternatives = {frozenset(path)-visible for path in group if path and set(path)<=pool}
        if not alternatives:
            return []
        if frozenset() in alternatives:
            continue
        states = minimal({s | t for s in states for t in alternatives if len(s|t)<=limit})
        if not states:
            break
    return states


def optimize(proofs,visible,pool,limit):
    """For each number of additional rules retain inclusion-minimal event unions."""
    if type(limit) is not int or not 0<=limit<=3 or not visible<=pool:
        raise ValueError("Invalid proof budget")
    frontier = {0:[frozenset()]}
    for code in RULES:
        groups = proofs.get(code)
        if not groups or covers(groups,visible):
            continue
        # Descending order means a rule can only contribute once.
        for score in sorted(frontier,reverse=True):
            proposals = extend(frontier[score],groups,visible,pool,limit)
            if proposals:
                frontier[score+1] = minimal(set(frontier.get(score+1,[])+proposals))
    return min(frontier[max(frontier)],key=lambda ids:(len(ids),sorted(ids)))


def select_grant(review,base,subject,approval,proofs):
    """Trusted service only. Never derive or widen permissions from a finding."""
    graph = review.graph
    if (not isinstance(base,Grant) or base.level(graph.case)!="P2"
            or type(base.events) is not frozenset or not isinstance(subject,str)
            or not subject.strip()):
        raise ValueError("Invalid P2 viewer")
    if approval is None:
        return base
    if (type(approval) is not Approval or approval.subject!=subject
            or approval.revision!=graph.revision or approval.base!=base
            or type(approval.pool) is not frozenset):
        raise ValueError("Wrong approval context")
    dimensions(graph,base,approval.pool)
    delta = optimize(proofs,base.events,approval.pool,approval.budget)
    if len(delta)>approval.budget or not delta<=approval.pool-base.events:
        raise ValueError("Invalid supplement")
    return replace(base,events=base.events|delta)


def certify(review,selected,proofs):
    """Return only verified rule packets for a single authorized snapshot."""
    if selected.level(review.graph.case)!="P2":
        raise ValueError("Access denied")
    view = review.allowed(selected)
    packets = {}
    for code in RULES:
        packet = review.release(code,selected)
        exact = packet["kind"]=="exact"
        groups = proofs.get(code)
        if (exact!=covers(groups,selected.events) or
                (exact and not check_paths(packet,view,groups))):
            raise ValueError("Proof mismatch")
        packets[code] = packet
    return packets,view
