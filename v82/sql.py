"""SQLite control for the four v8.2 log indicators.

The Python checker and SQL use the same input codec and output projection.
All joins, conflict checks, path choices, guards and quantifiers here are SQL.
No labels, reference graphs or results from the Python checker are inputs.
"""

import sqlite3
from contextlib import closing

from .semantics import normalize, packet, render

_SCHEMA = """
CREATE TABLE raw(
    i INTEGER PRIMARY KEY, eid TEXT, act TEXT, owner TEXT, life TEXT, t INTEGER,
    score REAL, cost REAL, amount REAL
);
"""

_INDEX = """
CREATE TEMP TABLE ev AS
SELECT *,
  CASE
    WHEN eid IS NOT NULL AND count(*) OVER (PARTITION BY eid)>1
      THEN 'CONFLICT/duplicate_event_id'
    WHEN act='O_Create Offer' AND owner<>eid THEN 'CONFLICT/conflicting_origin'
    WHEN eid IS NULL OR t IS NULL OR life<>'complete' THEN 'UNKNOWN/incomplete_event'
  END AS issue
FROM raw;
CREATE UNIQUE INDEX ix_row ON ev(i);
CREATE INDEX ix_activity ON ev(act);
CREATE INDEX ix_id ON ev(eid);
CREATE TEMP VIEW linked AS
SELECT e.*, o.i AS origin,
  coalesce(e.issue,
    CASE WHEN o.i IS NULL THEN 'UNKNOWN/missing_origin'
         WHEN o.issue IS NOT NULL THEN o.issue
         WHEN o.t=e.t THEN 'UNKNOWN/tied_origin'
         WHEN o.t>e.t THEN 'CONFLICT/reversed_origin'
    END) AS link_issue
FROM ev e LEFT JOIN ev o ON o.act='O_Create Offer' AND o.eid=e.owner;
CREATE TEMP TABLE outcomes(code TEXT, state TEXT);
"""

_CALL = """
WITH apps AS (
  SELECT * FROM ev WHERE act='A_Create Application'
), offers AS (
  SELECT * FROM ev WHERE act='O_Create Offer'
    AND (:owner IS NULL OR eid=:owner) AND (t IS NULL OR t<=:at)
), intro AS (
  SELECT a.i app, o.i offer, o.eid oid, o.t created,
    CASE
      WHEN (SELECT count(*) FROM apps)=0 THEN 'UNKNOWN/application_context'
      WHEN (SELECT count(*) FROM apps)>1 THEN 'CONFLICT/application_context'
      WHEN a.issue IS NOT NULL THEN a.issue
      WHEN a.t=:at THEN 'UNKNOWN/application_time'
      WHEN a.t>:at THEN 'CONFLICT/application_time'
      WHEN EXISTS (SELECT 1 FROM offers WHERE issue='CONFLICT/duplicate_event_id')
        THEN 'CONFLICT/duplicate_event_id'
      WHEN (SELECT count(*) FROM offers)=0 THEN 'UNKNOWN/missing_offer'
      WHEN (SELECT count(*) FROM offers)>1 THEN 'UNKNOWN/ambiguous_offer'
      WHEN o.issue IS NOT NULL THEN o.issue
      WHEN o.t<a.t THEN 'CONFLICT/offer_time'
      WHEN o.t=a.t OR o.t=:at THEN 'UNKNOWN/offer_time'
    END AS problem
  FROM (SELECT 1) base
  LEFT JOIN apps a ON 1 LEFT JOIN offers o ON 1
  LIMIT 1
), sends AS (
  SELECT e.*, x.created FROM ev e CROSS JOIN intro x
  WHERE e.act IN ('O_Sent (mail and online)', 'O_Sent (online only)')
    AND (e.owner IS NULL OR e.owner=x.oid) AND (t<=:at OR t IS NULL)
), context AS (
  SELECT x.*, (SELECT min(i) FROM sends) AS dispatch,
    coalesce((SELECT min(t) FROM sends),created) AS floor,
    coalesce(x.problem,
      CASE
        WHEN EXISTS (SELECT 1 FROM sends WHERE issue='CONFLICT/duplicate_event_id'
                      OR t<created) THEN 'CONFLICT/dispatch_conflict'
        WHEN EXISTS (SELECT 1 FROM sends WHERE owner IS NULL OR issue IS NOT NULL
                      OR t=created OR t=:at) THEN 'UNKNOWN/ambiguous_dispatch'
      END) AS problem2
  FROM intro x
), calls AS (
  SELECT e.*, (e.eid IS NOT NULL AND t IS NOT NULL AND t>floor AND t<:at) AS bound
  FROM ev e CROSS JOIN context x
  WHERE act='W_Call after offers' AND (e.owner IS NULL OR e.owner=x.oid)
    AND (t IS NULL OR t BETWEEN floor AND :at)
), phases AS (
  SELECT min(CASE WHEN bound AND life='complete' THEN i END) AS done,
         count(*) FILTER (WHERE bound AND life='schedule')>0 AS scheduled,
         count(*) FILTER (WHERE bound AND life='start')>0 AS started,
         count(*) FILTER (WHERE bound AND life='ate_abort')>0 AS aborted,
         count(*) FILTER (WHERE issue='CONFLICT/duplicate_event_id')>0 AS duplicate,
         count(*) FILTER (WHERE NOT bound OR life NOT IN
           ('schedule','start','resume','suspend','ate_abort','complete'))>0 AS suspect
  FROM calls
)
SELECT x.app, x.offer, x.dispatch, p.done, x.oid,
       p.scheduled, p.started, p.aborted, p.done IS NOT NULL AS completed,
       x.problem2 IS NULL AND NOT p.duplicate AS usable,
       coalesce(x.problem2,
         CASE WHEN p.duplicate THEN 'CONFLICT/duplicate_event_id'
              WHEN p.done IS NOT NULL THEN 'SATISFIED/recorded_completion'
              WHEN p.suspect THEN 'UNKNOWN/ambiguous_call'
              ELSE 'VIOLATION/no_recorded_completion' END) AS result
FROM context x CROSS JOIN phases p
"""

_DISPATCH = """
WITH candidates AS (
  SELECT i, owner, origin, coalesce(link_issue,
      CASE WHEN t=:at THEN 'UNKNOWN/tied_dispatch' END) AS gap
  FROM linked
  WHERE act='O_Sent (mail and online)' AND (owner IS NULL OR :owner IS NULL OR owner=:owner)
    AND (t IS NULL OR t BETWEEN :at-1209600000000000 AND :at)
), preferred AS (
  SELECT * FROM candidates ORDER BY gap IS NOT NULL, gap, i LIMIT 1
)
SELECT i AS sent, owner AS oid, origin,
  CASE WHEN i IS NULL THEN 'VIOLATION/no_recorded_dispatch_within_14d'
       ELSE coalesce(gap, 'SATISFIED/recorded_dispatch') END AS result
FROM (SELECT 1) base LEFT JOIN preferred ON 1
"""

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
      WHEN EXISTS (SELECT 1 FROM ev d WHERE d.owner=a.owner AND d.life='complete'
                   AND d.t<=:at AND d.act IN ('O_Refused','O_Cancelled'))
        THEN 'CONFLICT/terminal_conflict'
    END AS gap
  FROM (SELECT 1) base LEFT JOIN links l ON 1
  LEFT JOIN linked a ON a.i=l.i LEFT JOIN ev o ON a.origin=o.i
  LIMIT 1
)
SELECT *, gap IS NULL AS usable,
       coalesce(gap, CASE WHEN score IS NULL THEN 'UNKNOWN/missing_score'
                          WHEN score<0 THEN 'CONFLICT/negative_score'
                          WHEN score=0 THEN 'UNKNOWN/unverified_zero_score'
                          ELSE 'SATISFIED/positive_score' END) AS result
FROM chosen
"""

_COST = """
SELECT CASE WHEN cost IS NULL THEN 'UNKNOWN/missing_cost'
            WHEN cost>0 THEN 'SATISFIED/positive_cost'
            WHEN amount<=0 THEN 'CONFLICT/joint_nonpositive_amount_cost'
            ELSE 'VIOLATION/recorded_nonpositive_cost' END AS result
FROM ev WHERE i=:i
"""

_AGGREGATE = """
SELECT CASE WHEN count(*)=0 THEN :empty
            WHEN max(state='CONFLICT') THEN 'CONFLICT'
            WHEN max(state='VIOLATION') THEN 'VIOLATION'
            WHEN max(state='UNKNOWN') THEN 'UNKNOWN' ELSE 'SATISFIED' END AS universal,
       CASE WHEN count(*)=0 THEN :empty
            WHEN max(state='SATISFIED') THEN 'SATISFIED'
            WHEN max(state='CONFLICT') THEN 'CONFLICT'
            WHEN max(state='UNKNOWN') THEN 'UNKNOWN' ELSE 'VIOLATION' END AS existential
FROM outcomes WHERE code=:code
"""


def evaluate(rows):
    events = normalize(rows)
    results = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(_SCHEMA)
        db.executemany(
            "INSERT INTO raw VALUES (?,?,?,?,?,?,?,?,?)",
            ((i, *e) for i, e in enumerate(events)),
        )
        db.executescript(_INDEX)
        for code, activity, query in (
            ("R12", "A_Validating", _CALL),
            ("R15", "A_Cancelled", _DISPATCH),
            ("R17", "A_Pending", _SCORE),
            ("R21", "O_Create Offer", _COST),
        ):
            anchors = []
            for i, issue in db.execute(
                "SELECT i,issue FROM ev WHERE act=? ORDER BY i", (activity,)
            ):
                a = events[i]
                row = (
                    None
                    if issue
                    else db.execute(
                        query, {"i": i, "at": a.t, "owner": a.owner}
                    ).fetchone()
                )
                state, reason = (issue or row["result"]).split("/")
                path, owner, fields = (), None, {}
                if code == "R12":
                    valid = row is not None and row["usable"]
                    fields = {
                        k: bool(row[k]) if valid else None
                        for k in ("scheduled", "started", "aborted", "completed")
                    }
                    fields["content"] = "UNKNOWN"
                    if valid:
                        owner = row["oid"]
                        path = tuple(
                            events[row[k]]
                            for k in ("app", "offer", "dispatch", "done")
                            if row[k] is not None
                        )
                elif code == "R15" and state == "SATISFIED":
                    path = (events[row["origin"]], events[row["sent"]])
                    owner = row["oid"]
                elif code == "R17" and row is not None and row["usable"]:
                    path = (events[row["origin"]], events[row["accepted"]])
                    owner = row["oid"]
                elif code == "R21":
                    owner = a.eid
                    fields["cost_indicator"] = state
                anchors.append(packet(a, state, reason, path, owner, **fields))
                db.execute("INSERT INTO outcomes VALUES (?,?)", (code, state))
            universal, existential = db.execute(
                _AGGREGATE, {"code": code, "empty": "INACTIVE" if events else "UNKNOWN"}
            ).fetchone()
            facets = {"existential_state": existential} if code == "R21" else {}
            results[code] = render(code, anchors, universal, **facets)
    return results
