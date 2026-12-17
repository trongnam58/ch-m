"""Independent relational check of a single visible offer acceptance.

SQLite does the temporal and identifier joins. Scores stay TEXT until exact
Decimal comparison. A witness refers to a row in the original query.
"""

import sqlite3
from collections import defaultdict
from contextlib import closing
from decimal import Decimal

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp

from .evidence import is_anchor, normalize

# Restrict all joins, including the set of IDs seen, to the acceptance prefix.
# Attach a partial duplicate to a known creation only within the same source.
_MATCHES = """
WITH visible AS (
    SELECT * FROM events
    WHERE life IN ('', 'complete') AND (t IS NULL OR t <= :cutoff)
),
creations AS (
    SELECT * FROM visible WHERE act = :create
),
origins AS (
    SELECT * FROM creations WHERE owner = :owner OR eid = :owner
),
related AS (
    SELECT c.* FROM creations c
    WHERE c.owner = :owner OR c.eid = :owner OR EXISTS (
        SELECT 1 FROM origins o
        WHERE o.eid = c.eid AND o.source = c.source
    )
)
SELECT r.i, r.eid, r.owner, r.life, r.t, r.score,
       EXISTS (SELECT 1 FROM visible v WHERE v.owner = r.eid AND substr(v.act,1,2)='O_') AS also_offer
FROM related r ORDER BY r.i
"""


def check(events):
    """Return a proof without consulting the graph, ranks or unopened documents."""
    rows = [normalize(e) for e in events]
    refs = [e.get("event_node") or f"row:{i}" for i, e in enumerate(rows)]
    if len(set(refs)) != len(rows):
        raise ValueError("Duplicate event nodes")
    scope = [common.encode([e.get("source"), e.get("version")]) for e in rows]
    targets = [i for i, e in enumerate(rows) if is_anchor(e)]
    if len(targets) != 1:
        raise ValueError("SQL comparison requires one acceptance")
    (trigger,) = targets
    a = rows[trigger]
    owner = a["offer_id"]
    cutoff = timestamp(a["time"])
    seen = {trigger}
    gaps = set()
    if not owner or not a["event_id"]:
        gaps.add("identity")
    if not a["lifecycle"]:
        gaps.add("lifecycle")
    if cutoff is None:
        gaps.add("trigger")
    if len({e.get("case_id") for e in rows} - {None}) > 1:
        raise ValueError("SQL comparison requires one application")

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("""CREATE TABLE events (
            i INTEGER PRIMARY KEY, act TEXT, life TEXT, eid TEXT, owner TEXT,
            t INTEGER, score TEXT, source TEXT
        )""")
        db.executemany(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
            (
                (
                    i,
                    e["activity"],
                    e["lifecycle"],
                    e["event_id"],
                    e["offer_id"],
                    timestamp(e["time"]),
                    e["score"],
                    scope[i],
                )
                for i, e in enumerate(rows)
            ),
        )
        keys = {"owner": owner, "cutoff": cutoff, "create": d4.CREATE}
        matches = db.execute(_MATCHES, keys).fetchall()
        collisions = db.execute(
            """SELECT i FROM events WHERE act = :create AND eid = :anchor AND source = :scope
                AND life IN ('', 'complete') AND (t IS NULL OR t <= :cutoff)""",
            dict(keys, anchor=a["event_id"], scope=scope[trigger]),
        ).fetchall()
    if collisions:
        gaps.add("identity")
        seen.update(i for (i,) in collisions)
    if owner and cutoff is not None and not matches:
        gaps.add("creation")
    scores = set()
    dated = defaultdict(set)
    aliases = set()
    before = False
    for i, eid, raw, life, t, s, also_offer in matches:
        seen.add(i)
        if raw not in (None, owner) or (also_offer and eid != owner):
            gaps.add("conflicting_owner")
            if eid:
                aliases.add(eid)
        if not life:
            gaps.add("lifecycle")
        if not eid:
            gaps.add("creation")
        if t is None or t == cutoff:
            gaps.add("time")
        elif cutoff is not None and t < cutoff:
            before = True
        if eid and life == "complete" and t is not None:
            dated[scope[i], eid].add(t)
        if s is None:
            gaps.add("score")
        else:
            scores.add(Decimal(s))
    if aliases:
        for i, e in enumerate(rows):
            t = timestamp(e["time"])
            if (
                e["activity"].startswith("O_")
                and e["offer_id"] in aliases
                and e["lifecycle"] in ("complete", "")
                and (t is None or cutoff is not None and t <= cutoff)
            ):
                seen.add(i)
    if any(len(times) > 1 for times in dated.values()):
        gaps.add("conflicting_time")
    if len(scores) > 1:
        gaps.add("conflicting_score")
    if gaps.intersection(
        ("conflicting_owner", "conflicting_score", "conflicting_time")
    ):
        status = "CONFLICT"
    elif gaps or not before or not scores:
        status = "INSUFFICIENT"
    else:
        status = "ZERO" if scores == {0} else "POSITIVE"
    verified = (
        owner is not None
        and not gaps.intersection(("conflicting_owner", "identity"))
        and bool(a["lifecycle"])
    )
    return {
        "status": status,
        "signal": status if status in ("POSITIVE", "ZERO") else None,
        "confirmed": owner if verified else None,
        "owner_verified": verified,
        "consistency": "conflict"
        if status == "CONFLICT"
        else "incomplete"
        if gaps
        else "observed_consistent",
        "candidates": [owner] if verified and before else [],
        "witnesses": [refs[i] for i in sorted(seen)],
        "requests": [],
        "gaps": sorted(gaps),
    }
