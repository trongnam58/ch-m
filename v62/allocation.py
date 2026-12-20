"""Research-only least-disclosure scheduling under a *separate*, ex ante permission."""
from dataclasses import replace

from v5.graph import ACCEPT, CREATE, LINKABLE, SENT, ONLINE, key
from v60 import RULES
from v61.policy import CALL
from .proof import covers

SEED = "v62-optional-projection-1"


def channel(e):
    if e.act == CREATE or e.act in LINKABLE:
        return "offer"
    if e.act == CALL:
        return "call"
    return None


def simulate_pool(g, grant, percent=50):
    """Only the experimental runner may simulate extra permissions. Never the API."""
    if percent not in (0,25,50,75,100) or grant.level(g.case)!="P2":
        raise ValueError("Invalid experiment")
    extra = set()
    for e in g.events:
        kind = channel(e)
        if not kind or not e.eid or e.eid in grant.events:
            continue
        unit = e.owner if kind=="offer" else e.eid
        if int(key(SEED,g.case,kind,unit)[:8],16) < 2**32*percent//100:
            extra.add(e.eid)
    return grant.events | extra


def dimensions(g, grant, pool):
    if grant.level(g.case)!="P2" or not grant.events <= pool:
        raise ValueError("Ineligible viewer or scope")
    members = {e.eid:e for e in g.events if e.eid and g.one(e.eid) is e}
    if not pool <= members.keys():
        raise ValueError("Unknown or ambiguous event")
    offers = frozenset(k for k in pool if channel(members[k])=="offer")
    calls = frozenset(k for k in pool if channel(members[k])=="call")
    fixed = grant.events - offers - calls
    if pool - fixed - offers - calls:
        raise ValueError("Unrelated scope change")
    return fixed, ((offers,len(offers & grant.events)),(calls,len(calls & grant.events)))


def fits(ids, limits):
    return all(len(ids & bag)<=cap for bag,cap in limits)


def greedy(g, grant, pool):
    """Label-blind baseline with priority for common rule inputs, not conclusions."""
    fixed,limits = dimensions(g,grant,pool)
    priority = {CREATE:0, ACCEPT:1, SENT:2, ONLINE:2, CALL:0}
    def cost(k):
        e = g.one(k)
        return (priority.get(e.act,3), e.life!="complete", k not in grant.events, k)
    selected = set(fixed)
    for bag,cap in limits:
        selected.update(sorted(bag,key=cost)[:cap])
    return replace(grant,events=frozenset(selected))


def minimal(states):
    keep = []
    for subset in sorted(states,key=lambda s:(len(s),sorted(s))):
        if not any(smaller <= subset for smaller in keep):
            keep.append(subset)
    return keep


def plan(g, grant, approved_pool, proofs):
    """Pre-release batch planning. Do not add this view to a previously disclosed one.

    Each path is a set of event IDs. Supersets of a state with the same completed
    obligations are dominated because every remaining operation is set union.
    """
    fixed,limits = dimensions(g,grant,approved_pool)
    def extend(states, groups):
        for group in groups:
            candidates = [frozenset(path)-fixed for path in group if set(path)<=approved_pool]
            states = minimal({s | t for s in states for t in candidates if fits(s|t,limits)})
            if not states:
                break
        return states
    required = [c for c in RULES if covers(proofs.get(c),grant.events)]
    states = [frozenset()]
    for code in required:
        states = extend(states,proofs[code])
    if not states:
        raise ValueError("Original proof unavailable")
    frontier = {len(required):states}
    for code in RULES:
        if code not in proofs or code in required:
            continue
        # Carry both include and skip, never prune across different score levels.
        earlier = list(frontier.items())
        for score,old in earlier:
            expanded = extend(old,proofs[code])
            if expanded:
                frontier[score+1] = minimal(set(frontier.get(score+1,[])+expanded))
    best = max(frontier)
    selected = min(frontier[best],key=lambda s:(len(s-grant.events),len(s),sorted(s)))
    ids = fixed | selected
    # Keep old slots when possible. No other new event may be introduced as filler.
    for bag,cap in limits:
        free = cap-len(ids & bag)
        ids |= frozenset(sorted((grant.events & bag)-ids)[:free])
    if (not ids<=approved_pool or not fits(ids,limits) or len(ids)!=len(grant.events)
            or not all(covers(proofs[c],ids) for c in required)):
        raise ValueError("Invalid projection")
    return replace(grant,events=ids)
