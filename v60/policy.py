"""Trusted-side authorization, complete-history validation and minimal disclosure."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

from v5.graph import CREATE, SENT, ONLINE, Graph, key
from v5.symbolic import close_in_time
from v52.controls import YES, visible
from v55.mapping import describe
from v55.policy import APP, assess, valid_dispatch
from . import RULES


@dataclass(frozen=True)
class Grant:
    """Provisioned by a trusted caller, never constructed from an LLM or a chat message."""
    case: str
    role: str
    purpose: str
    assigned: bool
    revoked: bool
    acted: bool
    # Positive allowlist of event IDs, not a list of exceptions.
    events: frozenset[str]

    def level(self, case):
        if (not self.case or self.case != case or self.assigned is not True
                or self.revoked is not False or type(self.acted) is not bool):
            return None
        if (self.role, self.purpose) == ("auditor", "audit") and not self.acted:
            return "P2"
        if (self.role, self.purpose) == ("reviewer", "reconcile"):
            return "P1"
        if (self.role, self.purpose) == ("operator", "status"):
            return "P0"
        return None


@lru_cache(maxsize=1)
def catalog():
    return describe()


def context(code):
    # Typed traversal: rule -> legal node -> public cross-references.
    meta = catalog()[code]
    refs = sorted({t for rel, t in meta["references"] if rel == "REFERS_TO"})
    return {"clause": meta["clause"], "related": refs[:3],
            "indicator": meta["observed"], "limits": meta["missing"]}


def candidates(graph, code, anchor, events):
    """Superset built ONLY from visible temporal facts. Paths use internal UIDs."""
    rule = graph.rules[code]
    origins = {e.eid: e for e in events if e.act == CREATE and e.time is not None}
    if anchor.time is None:
        return
    for e in events:
        if (e.act != rule.a or e.life != "complete" or e.time is None
                or not close_in_time(e, anchor, rule)):
            continue
        if code == "R15":
            o = origins.get(e.owner)
            if o and o.time < e.time:
                yield (anchor.uid, e.uid, o.uid)
        elif code == "R12":
            # Include no-send alternatives as well. Hidden sends can invalidate them.
            for app in events:
                if app.act != APP or app.time is None:
                    continue
                for o in origins.values():
                    if not app.time < o.time < e.time:
                        continue
                    yield (anchor.uid, e.uid, app.uid, o.uid)
                    for sent in events:
                        if (sent.act in (SENT, ONLINE) and sent.owner == o.eid
                                and sent.time is not None and o.time < sent.time < e.time):
                            yield (anchor.uid, e.uid, app.uid, o.uid, sent.uid)


def valid(graph, code, events):
    """Check the chosen candidate against full history, including unseen neighbors."""
    if code == "R15":
        a, s, o = events
        return (not graph.issue(a) and valid_dispatch(graph, s)
                and graph.origin(s.owner) is o and close_in_time(s, a, graph.rules[code]))
    a, call, app, origin, *rest = events
    if (any(graph.issue(e) for e in (a, call, app, origin))
            or len(graph.members(APP)) != 1
            or not app.time < origin.time < call.time < a.time):
        return False
    if not rest:
        return not (graph.members(SENT) or graph.members(ONLINE))
    return (valid_dispatch(graph, rest[0]) and graph.origin(rest[0].owner) is origin
            and origin.time < rest[0].time < call.time)


class Review:
    """Keep internal evidence off the wire. Only release() produces viewer data."""
    def __init__(self, rows):
        self.graph = Graph.build(visible(rows), key("blind-view"))
        self.record = assess(rows)
        self.index = {e.uid: e for e in self.graph.events}

    def allowed(self, grant):
        # Order and aliases depend only on authorized events. No line gaps or digests.
        return sorted((e for e in self.graph.events if e.eid and e.eid in grant.events
                       and self.graph.one(e.eid) is e),
                      key=lambda e: (e.time is None, e.time or 0, e.eid))

    def eligible(self, code, visible_events):
        """One group per trigger. Each group requires a complete alternative path."""
        if self.record["decisions"][code] != YES:
            return []
        citations = self.record["details"][code]["citations"]
        seen = {e.uid for e in visible_events}
        if code not in ("R12", "R15"):
            # R17 and R20 retain existing proof. R21 needs every recorded creation.
            return [[(tuple(path), True)] if path and set(path) <= seen else []
                    for path in citations]
        anchors = self.graph.members(self.graph.rules[code].b)
        if len(anchors) != len(citations) or not all(a.uid in seen for a in anchors):
            return []
        groups = []
        for a in sorted(anchors, key=lambda e: (e.time, e.eid)):
            paths = candidates(self.graph, code, a, visible_events)
            groups.append([(p, valid(self.graph, code, [self.index[u] for u in p]))
                           for p in paths])
        return groups

    def release(self, code, grant):
        level = grant.level(self.graph.case)
        if level is None or code not in RULES:
            return {"kind": "withheld"}
        state = self.record["decisions"][code]
        out = {"rule": code, "status": state, "kind": "status", "legal_verdict": None,
               **context(code)}
        if state != YES or level == "P0":
            return out
        # P1 is limited to a fixed-scope existence assertion on a single R15 trigger.
        if level == "P1" and (code != "R15" or len(self.graph.members("A_Cancelled")) != 1):
            return out
        events = self.allowed(grant)
        groups = self.eligible(code, events)
        if not groups or not all(any(ok for _, ok in group) for group in groups):
            return out
        if level == "P1":
            # An OR is made over ALL visible candidates, never a secret-dependent subset.
            chosen = [p for p, _ in groups[0]]
            if len(chosen) > 2:
                return dict(out, kind="exists")
            kind = "either" if len(chosen) == 2 else "exact"
        else:
            chosen = [next(p for p, ok in group if ok) for group in groups]
            kind = "exact"
        refs = {e.uid: f"E{i}" for i, e in enumerate(events, 1)}
        return dict(out, kind=kind, evidence=[
            [{"ref": refs[u], "activity": self.index[u].act} for u in path]
            for path in chosen])


def explain(rows, code, grant):
    from v5.graph import CASE
    if not rows or not grant.level(rows[0].get(CASE)) or code not in RULES:
        return {"kind": "withheld"}
    return Review(rows).release(code, grant)
