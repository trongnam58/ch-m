"""Compute the full set of admissible witness alternatives on the trusted side."""
from v5.graph import ACCEPT, CREATE, DAY, ONLINE, SENT, identifier, check_link
from v52.controls import YES
from v55.policy import APP, AMOUNT, valid_dispatch
from v60 import RULES
from v61.policy import CALL


def positive(e, field):
    x = e.values.get(field)
    return type(x) in (float, int) and x > 0


def alternatives(g, code, a):
    if g.issue(a):
        return
    if code == "R15":
        for sent in g.members(SENT):
            if valid_dispatch(g,sent) and 0 < a.time - sent.time <= 14*DAY:
                yield a, sent, g.origin(sent.owner)
    elif code == "R12":
        apps = g.members(APP)
        if len(apps) != 1 or g.issue(apps[0]):
            return
        app = apps[0]
        sends = list(g.members(SENT)) + list(g.members(ONLINE))
        for call in g.members(CALL):
            if g.issue(call) or not app.time < call.time < a.time:
                continue
            if sends:
                for s in sends:
                    if not valid_dispatch(g,s):
                        continue
                    o = g.origin(s.owner)
                    if app.time < o.time < s.time < call.time:
                        yield a,call,app,o,s
            else:
                for o in g.members(CREATE):
                    if not g.issue(o) and app.time < o.time < call.time:
                        yield a,call,app,o
    elif code == "R17":
        accepted = [e for e in g.members(ACCEPT) if e.life == "complete"
                    and (e.time is None or e.time <= a.time)]
        if len(accepted)!=1:
            return
        s = accepted[0]
        if (g.issue(s,True) or s.time >= a.time or a.owner not in (None,s.owner)
                or check_link(g,s,s.owner,confirm=True)):
            return
        o = g.origin(s.owner)
        if positive(o,"CreditScore"):
            yield a,s,o
    elif code == "R21":
        if positive(a,"MonthlyCost") and identifier(a.values.get("OfferID")) in (None,a.eid):
            yield (a,)
    elif code == "R20" and positive(a,AMOUNT):
        yield (a,)


def obligations(review):
    """All groups are required, any path inside a group suffices. No projected replay."""
    out = {}
    g = review.graph
    for code in RULES:
        if review.record["decisions"][code] != YES:
            continue
        trigger = g.rules[code].b or g.rules[code].a
        groups = []
        for a in g.members(trigger):
            group = frozenset(tuple(e.eid for e in path) for path in alternatives(g,code,a))
            groups.append(group)
        if code=="R20":
            groups = [frozenset().union(*groups)]
        if not groups or not all(groups):
            # Fail closed for an unsupported graph or a disagreement between checkers.
            continue
        out[code] = tuple(groups)
    return out


def covers(groups, events):
    return bool(groups) and all(any(all(e in events for e in path) for path in group)
                                for group in groups)


def check_paths(packet, view, groups):
    if not groups or packet.get("kind") != "exact":
        return False
    aliases = {f"E{i}":e for i,e in enumerate(view,1)}
    paths = packet.get("evidence",[])
    if len(groups)!=len(paths):
        return False
    unmatched = list(groups)
    for p in paths:
        ids = []
        for ref in p:
            event = aliases.get(ref.get("ref"))
            if not event or ref!={"ref":ref["ref"],"activity":event.act}:
                return False
            ids.append(event.eid)
        matching = next((group for group in unmatched if tuple(ids) in group),None)
        if matching is None:
            return False
        unmatched.remove(matching)
    return not unmatched
