"""Independent relational audit for the four extended indicators."""

import sqlite3
from contextlib import closing

from v82 import sql as prior
from v82.semantics import packet, render

from .semantics import normalize

# Preserve lifecycle and dispatch validation. Rank only completions that can
# be attributed to the anchor's offer, keeping an uncertain row for review.
_CALL = f"""
WITH context83 AS ({prior._CALL}),
 candidates AS (
 SELECT c.i, c.owner,
 CASE WHEN c.owner=x.oid THEN 'explicit_offer'
      WHEN c.owner IS NULL AND NOT EXISTS (
        SELECT 1 FROM ev o WHERE o.act='O_Create Offer' AND o.eid IS NOT x.oid
        AND (o.t IS NULL OR o.t <= c.t)
      ) THEN 'single_possible_offer'
      ELSE 'unresolved' END AS scope
 FROM ev c CROSS JOIN context83 x
 JOIN ev o ON o.i=x.offer
 LEFT JOIN ev s ON s.i=x.dispatch
 WHERE x.result IN ('SATISFIED/recorded_completion','VIOLATION/no_recorded_completion')
   AND c.act='W_Call after offers' AND c.life='complete' AND c.eid IS NOT NULL
   AND c.t>coalesce(s.t,o.t) AND c.t<:at
   AND (c.owner=x.oid OR NOT EXISTS (
      SELECT 1 FROM ev other WHERE other.act='O_Create Offer' AND other.eid=c.owner
      AND other.issue IS NULL AND other.t<c.t))
), picked AS (
 SELECT * FROM candidates ORDER BY scope='unresolved', i LIMIT 1
)
SELECT x.app,x.offer,x.dispatch,x.oid,x.scheduled,x.started,x.aborted,x.completed,x.usable,
       p.i AS done, p.scope,
       CASE WHEN p.scope='unresolved' THEN 'UNKNOWN/ambiguous_call_owner'
            ELSE x.result END AS result
FROM context83 x LEFT JOIN picked p ON 1
"""

# Linked checks include origin ambiguity, reversed time and incomplete creation.
_ANCHOR = "SELECT link_issue FROM linked WHERE i=:i AND owner IS NOT NULL LIMIT 1"

_SCORE = """
WITH links AS (
  SELECT * FROM ev WHERE act='O_Accepted' AND (t IS NULL OR t<=:at)
    AND (:owner IS NULL OR owner IS NULL OR owner=:owner)
), chosen AS (
  SELECT a.owner AS oid, a.i AS accepted, a.origin, o.score,
    CASE
      WHEN EXISTS (SELECT 1 FROM links WHERE issue='CONFLICT/duplicate_event_id')
        THEN 'CONFLICT/duplicate_event_id'
      WHEN (SELECT count(*) FROM links)=0 THEN 'UNKNOWN/missing_acceptance'
      WHEN (SELECT count(*) FROM links)>1 THEN 'UNKNOWN/ambiguous_acceptance'
      WHEN a.link_issue IS NOT NULL THEN a.link_issue
      WHEN a.t=:at THEN 'UNKNOWN/tied_acceptance'
    END AS gap
  FROM (SELECT 1) base LEFT JOIN links l ON 1
  LEFT JOIN linked a ON a.i=l.i LEFT JOIN ev o ON a.origin=o.i
  LIMIT 1
), terminals AS (
  SELECT d.i,
    CASE WHEN d.owner IS NOT x.oid THEN 'UNKNOWN/unknown_terminal_owner'
         WHEN d.issue='CONFLICT/duplicate_event_id' THEN d.issue
         WHEN d.eid IS NULL THEN 'UNKNOWN/unknown_terminal_id'
         WHEN d.t IS NULL THEN 'UNKNOWN/unknown_terminal_time'
         ELSE 'CONFLICT/terminal_conflict' END AS reason
  FROM ev d CROSS JOIN chosen x
  WHERE x.gap IS NULL AND d.life='complete' AND d.act IN ('O_Refused','O_Cancelled')
    AND (d.t IS NULL OR d.t<=:at)
    AND (d.owner=x.oid OR NOT EXISTS (
        SELECT 1 FROM ev o WHERE o.act='O_Create Offer' AND o.eid=d.owner
        AND o.issue IS NULL AND (d.t IS NULL OR o.t<d.t)))
), witness AS (
  SELECT * FROM terminals ORDER BY CASE reason
    WHEN 'CONFLICT/terminal_conflict' THEN 1
    WHEN 'CONFLICT/duplicate_event_id' THEN 2
    ELSE 3 END, i LIMIT 1
)
SELECT x.*, gap IS NULL AS usable,
       CASE WHEN score<0 AND w.reason LIKE 'UNKNOWN/%' THEN NULL ELSE w.i END AS terminal,
       coalesce(gap, CASE WHEN w.reason LIKE 'CONFLICT/%' THEN w.reason
                          WHEN score<0 THEN 'CONFLICT/negative_score'
                          WHEN w.reason IS NOT NULL THEN w.reason
                          WHEN score IS NULL THEN 'UNKNOWN/missing_score'
                          WHEN score=0 THEN 'UNKNOWN/unverified_zero_score'
                          ELSE 'SATISFIED/positive_score' END) AS result
FROM chosen x LEFT JOIN witness w ON 1
"""


def _anchor(db, events, code, i, issue, query):
    a = events[i]
    params = {"i": i, "at": a.t, "owner": a.owner}
    if not issue and a.owner and code in ("R15", "R17"):
        issue = db.execute(_ANCHOR, params).fetchone()[0]
    row = None if issue else db.execute(query, params).fetchone()
    state, reason = (issue or row["result"]).split("/")
    columns, owner, fields = (), None, {}
    if code == "R12":
        valid = row is not None and row["usable"]
        fields = {
            k: bool(row[k]) if valid else None
            for k in ("scheduled", "started", "aborted", "completed")
        }
        fields["content"] = "UNKNOWN"
        if valid:
            owner = row["oid"]
            columns = ("app", "offer", "dispatch", "done")
            if row["scope"]:
                fields["call_scope"] = row["scope"]
    elif code == "R15" and state == "SATISFIED":
        columns = ("origin", "sent")
        owner = row["oid"]
    elif code == "R17" and row is not None and row["usable"]:
        columns = ("origin", "accepted", "terminal")
        owner = row["oid"]
    elif code == "R21":
        owner = a.eid
        fields["cost_indicator"] = state
    if code in ("R12", "R15", "R17"):
        fields["anchor_scope"] = "offer" if a.owner else "application"
    path = tuple(events[row[k]] for k in columns if row[k] is not None)
    return packet(a, state, reason, path, owner, **fields)


def audit(events):
    results = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(prior._SCHEMA)
        db.executemany(
            "INSERT INTO raw VALUES (?,?,?,?,?,?,?,?,?)",
            ((i, *event) for i, event in enumerate(events)),
        )
        db.executescript(prior._INDEX)
        for code, activity, query in (
            ("R12", "A_Validating", _CALL),
            ("R15", "A_Cancelled", prior._DISPATCH),
            ("R17", "A_Pending", _SCORE),
            ("R21", "O_Create Offer", prior._COST),
        ):
            anchors = []
            for i, issue in db.execute(
                "SELECT i,issue FROM ev WHERE act=? ORDER BY i", (activity,)
            ):
                item = _anchor(db, events, code, i, issue, query)
                anchors.append(item)
                db.execute("INSERT INTO outcomes VALUES (?,?)", (code, item["state"]))
            universal, existential = db.execute(
                prior._AGGREGATE,
                {"code": code, "empty": "INACTIVE" if events else "UNKNOWN"},
            ).fetchone()
            facets = {"existential_state": existential} if code == "R21" else {}
            results[code] = render(code, anchors, universal, **facets)
    return results


def evaluate(rows):
    return audit(normalize(rows))
