"""Object KG, relational and trace controls. No clean labels enter these functions."""

import sqlite3
from collections import defaultdict

from src.kg import loan_workflow as wf
from v37 import screen

from . import CODES
from . import model as m


def result(rows):
    statuses = [r["status"] for r in rows]
    state = next(
        (v for v in ("CONFLICT", "VIOLATION", "UNKNOWN", "SATISFIED") if v in statuses),
        "INACTIVE",
    )
    return {"status": state, "anchors": rows, "n": len(rows)}


def point(e, status, reason, witness=None, requests=()):
    return {
        "anchor": e.pos,
        "status": status,
        "reason": reason,
        "witness": None if witness is None else witness.pos,
        "requests": list(requests),
    }


class Graph:
    """One application. Owner edges never cross a source, version or case."""

    def __init__(self, events):
        self.by_act = defaultdict(list)
        self.by_owner = defaultdict(list)
        self.origins = defaultdict(list)
        self.ids = defaultdict(list)
        self.copies = defaultdict(list)
        seen = {}
        for e in events:
            sig = e.signature()
            if e.eid and sig in seen:
                self.copies[seen[sig]].append(e.pos)
                continue
            seen[sig] = e.pos
            if e.eid:
                self.ids[e.eid].append(e)
            if e.owner:
                self.by_owner[e.owner].append(e)
            if e.act == m.CREATE and e.owner:
                self.origins[e.owner].append(e)
            self.by_act[e.act].append(e)
        self.events = sorted(
            (e for group in self.by_act.values() for e in group), key=m.chronological
        )
        self.conflicts = {key for key, group in self.ids.items() if len(group) > 1}
        self.unresolved = [
            e for e in self.events if not e.owner or e.owner not in self.origins
        ]

    def edge(self, e):
        if e.eid in self.conflicts or e.owner in self.conflicts:
            return "CONFLICT", "resolve_identity"
        if not e.eid or not e.owner:
            return "UNKNOWN", "verify_identity"
        nodes = self.origins.get(e.owner, [])
        if not nodes:
            return "UNKNOWN", "locate_creation"
        origin = nodes[0]
        if len(nodes) > 1 or origin.offer not in (None, e.owner):
            return "CONFLICT", "resolve_creation"
        if origin.life != "complete" or e.life != "complete":
            return "UNKNOWN", "verify_lifecycle"
        if e.time is None or origin.time is None:
            return "UNKNOWN", "verify_time"
        if e.act != m.CREATE:
            if origin.time > e.time:
                return "CONFLICT", "resolve_time"
            if origin.time == e.time:
                return "UNKNOWN", "verify_time"
        return None

    def check(self, k, e, targets, reverse):
        issue = self.edge(e)
        if issue:
            return point(e, *issue, requests=[issue[1]])
        ambiguous = []
        for t in sorted(self.by_owner[e.owner] + self.unresolved, key=m.chronological):
            if t.act not in targets:
                continue
            left, right = (t, e) if reverse else (e, t)
            if left.time is not None and right.time is not None:
                if left.time > right.time:
                    if k in ("R04", "R18"):
                        ambiguous.append(("CONFLICT", "resolve_time"))
                    continue
                if k == "R16" and right.time - left.time > 30 * m.DAY:
                    continue
            issue = self.edge(t)
            if issue:
                ambiguous.append(issue)
                continue
            if left.time == right.time:
                ambiguous.append(("UNKNOWN", "verify_order"))
                continue
            if k == "R04":
                if any(
                    r.time is not None and left.time < r.time < right.time
                    for r in self.events
                ):
                    continue
                if any(
                    r.time is None
                    or (r not in (t, e) and r.time in (left.time, right.time))
                    for r in self.events
                ):
                    ambiguous.append(("UNKNOWN", "verify_adjacency"))
                    continue
            if k == "R18":
                if t.terms is None:
                    ambiguous.append(("UNKNOWN", "obtain_terms"))
                    continue
                if t.terms <= 0:
                    return point(
                        e, "VIOLATION", "nonpositive_terms", t, ["check_signed_terms"]
                    )
            return point(e, "SATISFIED", "same_offer", t)
        if ambiguous:
            state, why = next(
                (i for i in ambiguous if i[0] == "CONFLICT"), ambiguous[0]
            )
            return point(e, state, why, requests=sorted({i[1] for i in ambiguous}))
        return point(
            e,
            "VIOLATION",
            "no_matching_event_on_trace",
            requests=["verify_record_coverage"],
        )


def object_panel(events, channel=m.MAIN):
    graph = Graph(events)
    panel = {}
    for k in CODES:
        anchors, targets, reverse = m.definition(k, channel)
        rows = [
            graph.check(k, e, targets, reverse)
            for e in graph.events
            if e.act in anchors
        ]
        panel[k] = result(rows)
    return panel


def application_graph(events, channel=m.MAIN):
    if not events:
        return {k: result([]) for k in CODES}
    case = screen.graph(
        [{**e.raw(), wf.CASE: "blind", "_position": e.pos} for e in events]
    )
    out = {}
    for k, rule in m.CONTRACTS.items():
        p = screen.evaluate(case, rule, channel, "blind")
        out[k] = {
            "status": {
                "VACUOUS": "INACTIVE",
                "SATISFIED": "SATISFIED",
                "VIOLATION": "VIOLATION",
                "CONFLICT": "CONFLICT",
            }.get(p["reason"], "UNKNOWN")
        }
    return out


def flat_panel(events):
    seq = sorted(events, key=m.chronological)
    out = {}
    for k in CODES:
        anchors, targets, rev = m.definition(k)
        rows = []
        for i, e in enumerate(seq):
            if e.act not in anchors:
                continue
            maybe = False
            for j, t in enumerate(seq):
                if t.act not in targets:
                    continue
                if e.time is None or t.time is None or e.time == t.time:
                    maybe = True
                    continue
                gap = i - j if rev else j - i
                if gap <= 0 or k == "R04" and gap != 1:
                    continue
                if k == "R16" and e.time - t.time > 30 * m.DAY:
                    continue
                if k == "R18" and t.terms is None:
                    maybe = True
                    continue
                if k == "R18" and t.terms <= 0:
                    continue
                rows.append(point(e, "SATISFIED", "flat", t))
                break
            else:
                rows.append(point(e, "UNKNOWN" if maybe else "VIOLATION", "flat"))
        out[k] = result(rows)
    return out


# One SQL query per rule. Use parameters for all data and an explicit object join.
def sql_panel(events, scoped):
    db = sqlite3.connect(":memory:")
    try:
        db.execute(
            "CREATE TABLE ev(pos INTEGER, act TEXT, ts INTEGER, owner TEXT, terms REAL, eid TEXT, life TEXT, raw TEXT)"
        )
        db.executemany(
            "INSERT INTO ev VALUES (?,?,?,?,?,?,?,?)",
            [
                (e.pos, e.act, e.time, e.owner, e.terms, e.eid, e.life, e.offer)
                for e in events
            ],
        )
        out = {}
        for k in CODES:
            (a,), (b,), rev = m.definition(k)
            valid = "x.ts IS NOT NULL"
            matched = "t.ts < x.ts" if rev else "t.ts > x.ts"
            maybe = "t.ts IS NULL OR t.ts=x.ts"
            if k == "R04":
                matched += (
                    " AND NOT EXISTS(SELECT 1 FROM ev j WHERE j.ts>t.ts AND j.ts<x.ts)"
                )
                valid += " AND NOT EXISTS(SELECT 1 FROM ev j WHERE j.ts IS NULL)"
            if k == "R16":
                matched += " AND x.ts-t.ts<=2592000000000000"
            if k == "R18":
                maybe += " OR (t.ts<x.ts AND t.terms IS NULL)"
                matched += " AND t.terms>0"
            if scoped:
                valid += """ AND x.owner IS NOT NULL AND x.life='complete' AND x.eid IS NOT NULL
                    AND (SELECT COUNT(*) FROM ev c WHERE c.act='O_Create Offer' AND c.eid=x.owner AND c.life='complete' AND (c.raw IS NULL OR c.raw=c.eid) AND c.ts IS NOT NULL AND (c.pos=x.pos OR c.ts<x.ts))=1"""
                maybe = (
                    "(t.owner IS NULL OR (t.owner=x.owner AND ("
                    + maybe
                    + " OR t.life!='complete' OR t.eid IS NULL)))"
                )
                matched += (
                    " AND t.owner=x.owner AND t.life='complete' AND t.eid IS NOT NULL"
                )
            query = f"""SELECT x.pos,CASE WHEN NOT ({valid}) THEN 'UNKNOWN'
              WHEN EXISTS(SELECT 1 FROM ev t WHERE t.act=? AND ({matched})) THEN 'SATISFIED'
              WHEN EXISTS(SELECT 1 FROM ev t WHERE t.act=? AND ({maybe})) THEN 'UNKNOWN'
              ELSE 'VIOLATION' END FROM ev x WHERE x.act=?"""
            out[k] = result(
                [
                    {"anchor": i, "status": status}
                    for i, status in db.execute(query, (b, b, a))
                ]
            )
        return out
    finally:
        db.close()
