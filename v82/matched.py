"""Paired eight-indicator audit. Output is descriptive, never a legal verdict."""

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

from . import semantics as sem
from .workflow import CONFLICT, NO, OFF, UNK, YES

DAY = 86400 * 10**9
# Activation, wanted event, direction (+ after, - before), maximum distance.
RULES = {
    "R05": ("O_Created", sem.SENT, 1, None),
    "R07": (sem.ACCEPT, sem.SENT, -1, None),
    "R09": (sem.CREATE, sem.SENT, 1, None),
    "R16": ("O_Cancelled", sem.SENT, -1, 30 * DAY),
}


def _item(event, owner, state, origin=None, paths=()):
    reason = {
        CONFLICT: "conflict_event",
        UNK: "check_time_or_link",
        NO: "no_recorded_dispatch",
        YES: "same_offer",
    }[state]
    path = ([origin] if origin else []) + ([paths[0]] if paths else []) + [event.eid]
    return {
        "anchor": event.eid,
        "owner": owner,
        "state": state,
        "reasons": [reason],
        "evidence": list(dict.fromkeys(i for i in path if i)),
        "witnesses": list(paths),
    }


def objects(events):
    """Find witnesses by navigating event -> origin -> dispatch."""
    counts = Counter(e.eid for e in events if e.eid)
    origins = {e.eid: e for e in events if e.act == sem.CREATE and e.eid}
    edges = defaultdict(list)
    for e in events:
        if e.act == sem.SENT:
            edges[e.owner if e.owner in origins else None].append(e)

    def valid(e):
        return bool(e and e.eid and e.t is not None and e.life == "complete")

    def inspect(a, direction, window):
        owner = a.eid if a.act == sem.CREATE else a.owner
        root = origins.get(owner)
        if (
            counts[a.eid] > 1
            or counts[owner] > 1
            or (root and root.owner and root.owner != owner)
        ):
            return _item(a, owner, CONFLICT)
        if not valid(a) or not valid(root):
            return _item(a, owner, UNK)
        if a.act != sem.CREATE and a.t <= root.t:
            return _item(a, owner, UNK if a.t == root.t else CONFLICT)
        paths, uncertain = [], False
        for e in edges[owner] + edges[None]:
            if e.owner == owner and counts[e.eid] > 1:
                return _item(a, owner, CONFLICT)
            if not valid(e):
                uncertain = True
                continue
            delay = (e.t - a.t) * direction
            if not delay or e.t <= root.t:
                uncertain = True
            elif delay > 0 and (window is None or delay <= window):
                if e.owner == owner:
                    paths.append(e.eid)
                else:
                    uncertain = True
        return _item(a, owner, YES if paths else UNK if uncertain else NO, owner, paths)

    results = {}
    for code, (activation, _, direction, window) in RULES.items():
        group = [inspect(e, direction, window) for e in events if e.act == activation]
        states = {item["state"] for item in group}
        value = next(
            (s for s in (CONFLICT, NO, UNK, YES) if s in states), OFF if events else UNK
        )
        results[code] = sem.render(code, group, value)
    return results


# Build the same ownership and order predicates as a relational query. Positions
# break display ties only. No event may satisfy a strict precedence at equal time.
QUERY = """
WITH numbered AS (
 SELECT *, CASE WHEN act=:create THEN id ELSE offer END owner,
 count(id) OVER (PARTITION BY id) AS copies FROM ev
), origins AS (
 SELECT id, min(pos) AS first_pos FROM numbered WHERE act=:create AND id IS NOT NULL GROUP BY id
), links AS (
 SELECT e.*,r.id AS origin,r.offer AS parent,r.t AS born,r.life AS created,
        (SELECT count(*) FROM ev z WHERE z.id=e.owner) AS owner_copies
 FROM numbered e LEFT JOIN origins o ON o.id=e.owner
 LEFT JOIN numbered r ON r.pos=o.first_pos
), joined AS (
 SELECT a.pos, a.owner, b.pos witness, b.id bid,
 CASE WHEN a.copies>1 OR a.owner_copies>1 OR a.parent<>a.owner THEN 4
      WHEN a.id IS NULL OR a.t IS NULL OR a.life!='complete' OR a.born IS NULL
        OR a.created!='complete' OR (a.act<>:create AND a.t=a.born) THEN 3
      WHEN a.act<>:create AND a.t<a.born THEN 4 ELSE 0 END base,
 CASE WHEN b.pos IS NULL THEN 0
      WHEN b.owner=a.owner AND b.copies>1 THEN 4
      WHEN b.id IS NULL OR b.t IS NULL OR b.life!='complete'
        OR a.t=b.t OR b.t<=a.born THEN 1
      WHEN (b.t-a.t)*:direction>0 AND (:window IS NULL OR (b.t-a.t)*:direction<=:window)
        THEN CASE WHEN b.owner=a.owner THEN 2 ELSE 1 END
      ELSE 0 END match_kind
 FROM links a LEFT JOIN links b ON b.act=:target AND (b.owner=a.owner OR b.origin IS NULL)
 WHERE a.act=:activation
), best AS (
 SELECT pos,owner,base,CASE WHEN base>0 THEN base ELSE max(match_kind) END score
 FROM joined GROUP BY pos
)
SELECT b.pos,b.owner,b.base,b.score,j.bid,
 MAX(CASE b.score WHEN 4 THEN 4 WHEN 0 THEN 3 WHEN 2 THEN 1 ELSE 2 END) OVER () overall
 FROM best b LEFT JOIN joined j ON j.pos=b.pos AND b.score=2 AND j.match_kind=2
 ORDER BY b.pos,j.witness
"""


def relational(events):
    results = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE ev(pos INTEGER PRIMARY KEY,id,act,offer,life,t INTEGER)"
        )
        db.executemany(
            "INSERT INTO ev VALUES (?,?,?,?,?,?)",
            ((i, e.eid, e.act, e.owner, e.life, e.t) for i, e in enumerate(events)),
        )
        for code, (activation, target, direction, window) in RULES.items():
            rows = {}
            state = OFF if events else UNK
            for i, owner, base, score, bid, overall in db.execute(
                QUERY,
                {
                    "create": sem.CREATE,
                    "activation": activation,
                    "target": target,
                    "direction": direction,
                    "window": window,
                },
            ):
                state = (None, YES, UNK, NO, CONFLICT)[overall]
                args = rows.setdefault(i, (owner, base, score, []))
                if bid:
                    args[3].append(bid)
            group = [
                _item(
                    events[i],
                    owner,
                    (NO, UNK, YES, UNK, CONFLICT)[score],
                    None if base or score == 4 else owner,
                    paths,
                )
                for i, (owner, base, score, paths) in rows.items()
            ]
            results[code] = sem.render(code, group, state)
    return results


def evaluate(rows, backend):
    if backend == "kg":
        return objects(sem.normalize(rows)) | sem.evaluate(rows)
    if backend == "sql":
        from . import sql

        return relational(sem.normalize(rows)) | sql.evaluate(rows)
    raise ValueError("Unknown backend")


def compare(rows):
    rows = list(rows)
    return {backend: evaluate(rows, backend) for backend in ("kg", "sql")}
