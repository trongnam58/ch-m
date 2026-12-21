"""Independent SQLite witness audit for the fourteen rules outside v82.matched.

Only audit() reads v5.5 decisions. evaluate() never imports the decision engine.
"""

import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing
from math import isnan
from numbers import Real

from . import semantics as sem
from .sql import _AGGREGATE, _INDEX, _SCHEMA
from .workflow import NO, OFF, UNK, YES

# Incomplete inventory or adjacency never certifies a negative or positive case.
SCOPES = {
    "R01": "recorded_pair",
    "R02": "explicit_counterexample_only",
    "R03": "confirm_adjacency",
    "R04": "confirm_adjacency",
    "R06": "confirm_refusal_coverage",
    "R08": "recorded_pair",
    "R10": "explicit_counterexample_only",
    "R11": "confirm_open_inventory",
    "R13": "conditional_recorded_pair",
    "R14": "accepted_offer_amount",
    "R18": "dispatched_offer_terms",
    "R19": "accepted_offer_selection",
    "R20": "positive_request_only",
    "R22": "confirm_open_inventory",
}

# SQL returns the anchor, related event, originating offer, owner ID, state/reason.
# The ordinal locates a row only. It is never used as a causal clock.
_PAIRS = """
WITH links AS (
 SELECT a.i anchor, a.issue, a.kind,
   (SELECT b.i FROM ev b WHERE b.act=:other AND b.issue IS NULL
    AND ((:direction=1 AND b.t>a.t) OR (:direction=-1 AND b.t<a.t))
    ORDER BY b.t,b.eid LIMIT 1) witness
 FROM ev a WHERE a.act=:trigger
 AND (:code!='R13' OR a.kind IS NULL OR a.kind='Limit raise')
)
SELECT anchor,witness,NULL,NULL,coalesce(issue,
 CASE WHEN :code='R13' AND kind IS NULL THEN 'UNKNOWN/missing_application_type'
      WHEN witness IS NULL THEN 'UNKNOWN/need_complete_history'
      WHEN :code='R02' THEN 'VIOLATION/forbidden_pair'
      ELSE 'SATISFIED/recorded_pair' END)
FROM links ORDER BY anchor
"""

_COEXISTENCE = """
WITH pairs AS (
 SELECT a.i anchor,a.identity_issue,
   (SELECT b.i FROM ev b WHERE b.act IN ('A_Pending','A_Cancelled') AND b.act<>a.act
     AND b.identity_issue IS NULL ORDER BY b.i LIMIT 1) witness
 FROM ev a WHERE a.act IN ('A_Pending','A_Cancelled')
)
SELECT anchor,witness,NULL,NULL,coalesce(identity_issue,
 CASE WHEN EXISTS(SELECT 1 FROM pairs WHERE identity_issue IS NOT NULL)
       THEN 'UNKNOWN/verify_other_identity'
      WHEN witness IS NOT NULL THEN 'VIOLATION/forbidden_pair'
      ELSE 'UNKNOWN/need_complete_history' END)
FROM pairs ORDER BY anchor
"""

_REQUEST = """
WITH ranked AS (
 SELECT i,identity_issue,requested FROM ev WHERE act='A_Create Application'
 ORDER BY coalesce(identity_issue IS NULL AND requested>0,0) DESC,i LIMIT 1
), amounts AS (
 SELECT min(requested) lo,max(requested) hi,max(invalid_amount) invalid FROM ev
)
SELECT r.i,NULL,NULL,NULL,
 CASE WHEN a.invalid OR a.lo<>a.hi THEN 'CONFLICT/conflicting_request'
      WHEN r.identity_issue IS NOT NULL THEN r.identity_issue
      WHEN r.requested>0 THEN 'SATISFIED/positive_request'
      ELSE 'UNKNOWN/need_positive_request' END
FROM amounts a LEFT JOIN ranked r ON 1
"""

# Verify the complete path to the same accepted offer. A second possible origin
# prevents a categorical assertion without independent attribution.
_PENDING = """
WITH matches AS (
 SELECT p.i anchor,p.t pending_time,p.owner declared,p.issue,
    count(a.i) candidates,min(a.i) accepted
 FROM ev p LEFT JOIN ev a ON a.act='O_Accepted' AND a.life='complete'
   AND (a.t<=p.t OR a.t IS NULL)
 WHERE p.act='A_Pending' GROUP BY p.i
)
SELECT p.anchor,a.i,a.origin,a.owner,coalesce(p.issue,
 CASE WHEN p.candidates<>1 THEN 'UNKNOWN/ambiguous_acceptance'
      WHEN a.link_issue IS NOT NULL THEN a.link_issue
      WHEN p.declared<>a.owner THEN 'CONFLICT/pending_owner'
      WHEN p.pending_time=a.t THEN 'UNKNOWN/tied_acceptance'
      WHEN a.owner IN (SELECT owner FROM disputed) THEN 'CONFLICT/offer_history'
      WHEN :code='R06' THEN 'UNKNOWN/verify_refusal_coverage'
      WHEN a.owner IN (SELECT owner FROM unreliable) THEN 'UNKNOWN/incomplete_history'
      WHEN EXISTS(SELECT 1 FROM ev z WHERE z.act='O_Accepted'
        AND (z.t IS NULL OR z.t<=p.pending_time)
        AND z.life NOT IN ('complete','schedule','start','resume','suspend','ate_abort'))
        THEN 'UNKNOWN/ambiguous_acceptance'
      WHEN (SELECT count(*) FROM ev WHERE act='O_Create Offer'
            AND (t IS NULL OR t<=a.t))>1 THEN 'UNKNOWN/verify_multiple_offers'
      WHEN EXISTS(SELECT 1 FROM orphan) THEN 'UNKNOWN/verify_inventory'
      WHEN :code='R14' AND o.amount<=0 AND o.cost<=0 THEN 'CONFLICT/amount_and_cost'
      WHEN :code='R14' AND o.amount IS NULL THEN 'UNKNOWN/missing_amount'
      WHEN :code='R14' AND o.amount<=0 THEN 'VIOLATION/nonpositive_amount'
      WHEN :code='R19' AND o.chosen IS NULL THEN 'UNKNOWN/missing_selection'
      WHEN :code='R19' AND o.chosen=0 THEN 'VIOLATION/not_selected'
      ELSE 'SATISFIED/accepted_offer' END)
FROM matches p LEFT JOIN linked a ON a.i=p.accepted AND p.candidates=1
 LEFT JOIN ev o ON o.i=a.origin ORDER BY p.anchor
"""

_ORIGIN = """
SELECT a.i,NULL,a.origin,a.owner,coalesce(a.link_issue,
 CASE WHEN a.owner IN (SELECT owner FROM disputed) THEN 'CONFLICT/offer_history'
      WHEN :code='R04' THEN CASE WHEN EXISTS(
       SELECT 1 FROM ev z WHERE z.i NOT IN (a.i,a.origin)
          AND (z.t IS NULL OR z.t BETWEEN o.t AND a.t))
       THEN 'UNKNOWN/verify_adjacency' ELSE 'UNKNOWN/confirm_adjacent_creation' END
      WHEN a.owner IN (SELECT owner FROM unreliable) THEN 'UNKNOWN/incomplete_history'
      WHEN o.terms IS NULL THEN 'UNKNOWN/missing_terms'
      WHEN o.terms<=0 THEN 'VIOLATION/nonpositive_terms'
      WHEN EXISTS(SELECT 1 FROM orphan) THEN 'UNKNOWN/verify_inventory'
      ELSE 'SATISFIED/positive_terms' END)
FROM linked a LEFT JOIN ev o ON a.origin=o.i WHERE a.act=:trigger ORDER BY a.i
"""

_ADJACENT = """
SELECT a.i,p.i,a.origin,a.owner,coalesce(a.link_issue,p.issue,
 CASE WHEN a.owner IN (SELECT owner FROM disputed) THEN 'CONFLICT/offer_history'
      WHEN p.owner<>a.owner THEN 'CONFLICT/pending_owner'
      WHEN p.i IS NULL OR EXISTS(
        SELECT 1 FROM ev z WHERE z.i NOT IN (a.i,p.i)
          AND (z.t IS NULL OR z.t BETWEEN a.t AND p.t))
      THEN 'UNKNOWN/verify_adjacency' ELSE 'UNKNOWN/confirm_adjacent_acceptance' END)
FROM linked a LEFT JOIN ev p ON p.i=(
 SELECT b.i FROM ev b WHERE b.act='A_Pending' AND b.t>a.t ORDER BY b.t,b.eid LIMIT 1
) WHERE a.act='O_Accepted' ORDER BY a.i
"""

_CANCEL = """
SELECT a.i,c.i,o.i,o.eid,coalesce(a.issue,o.issue,
 CASE WHEN o.t=a.t THEN 'UNKNOWN/verify_open_time'
      WHEN o.eid IN (SELECT owner FROM disputed) THEN 'CONFLICT/offer_history'
      WHEN c.i IS NULL THEN 'UNKNOWN/verify_open_offer'
      ELSE 'UNKNOWN/confirm_recorded_cancellation' END)
FROM ev a JOIN ev o ON o.act='O_Create Offer' AND (o.t<=a.t OR o.t IS NULL OR a.t IS NULL)
LEFT JOIN linked c ON c.i=(
 SELECT r.i FROM linked r WHERE r.act='O_Cancelled' AND r.owner=o.eid
   AND r.link_issue IS NULL AND r.t>a.t AND (:code='R11' OR r.t-a.t<=:window)
 ORDER BY r.t,r.eid LIMIT 1)
WHERE a.act='A_Cancelled' AND NOT EXISTS(
 SELECT 1 FROM linked z WHERE z.act IN ('O_Cancelled','O_Accepted','O_Refused')
  AND z.owner=o.eid AND z.link_issue IS NULL AND z.t<a.t
) ORDER BY a.i,o.i
"""

_EXTRA = """
ALTER TABLE raw ADD COLUMN kind;
ALTER TABLE raw ADD COLUMN chosen;
ALTER TABLE raw ADD COLUMN terms;
ALTER TABLE raw ADD COLUMN requested;
ALTER TABLE raw ADD COLUMN invalid_amount;
"""

_CHECKS = """
ALTER TABLE ev ADD COLUMN identity_issue;
UPDATE ev SET identity_issue=CASE
 WHEN issue='CONFLICT/duplicate_event_id' THEN issue
 WHEN eid IS NULL OR life<>'complete' THEN 'UNKNOWN/verify_identity' END;
CREATE TEMP TABLE stages AS
SELECT *, CASE WHEN act='O_Created' THEN 1
               WHEN act IN ('O_Sent (mail and online)','O_Sent (online only)') THEN 2
               WHEN act='O_Returned' THEN 3 ELSE 4 END stage
FROM linked WHERE act IN ('O_Created','O_Sent (mail and online)','O_Sent (online only)',
                           'O_Returned','O_Cancelled','O_Accepted','O_Refused');
CREATE TEMP TABLE orphan AS SELECT i FROM stages WHERE origin IS NULL;
CREATE TEMP TABLE unreliable AS
 SELECT DISTINCT a.owner FROM stages a WHERE a.link_issue IS NOT NULL
 OR EXISTS(SELECT 1 FROM stages b WHERE b.owner=a.owner AND a.i<>b.i AND a.t=b.t);
CREATE TEMP TABLE disputed AS
 SELECT DISTINCT a.owner FROM stages a LEFT JOIN stages b ON b.owner=a.owner AND a.i<>b.i
 WHERE a.link_issue LIKE 'CONFLICT/%' OR
    (a.life='complete' AND b.life='complete' AND
     ((a.stage=b.stage AND a.stage IN (1,2,4)) OR (a.stage<b.stage AND a.t>b.t)));
"""

_QUERIES = {
    "R01": (_PAIRS, "A_Concept", sem.APP, -1),
    "R02": (_PAIRS, "A_Denied", "A_Pending", 1),
    "R03": (_ADJACENT,),
    "R04": (_ORIGIN, "O_Created"),
    "R06": (_PENDING,),
    "R08": (_PAIRS, "A_Accepted", sem.CREATE, 1),
    "R10": (_COEXISTENCE,),
    "R11": (_CANCEL,),
    "R13": (_PAIRS, sem.APP, "A_Accepted", 1),
    "R14": (_PENDING,),
    "R18": (_ORIGIN, sem.SENT),
    "R19": (_PENDING,),
    "R20": (_REQUEST,),
    "R22": (_CANCEL,),
}


def _facts(rows, events):
    # Never assign a duplicate ID's last amount to all rows with that ID.
    # normalize() uses stable ordering, including for equal observable events.
    grouped = defaultdict(deque)
    for row in rows:
        grouped[sem.normalize([row])[0]].append(row)
    for i, event in enumerate(events):
        r = grouped[event].popleft()
        amount = r.get("case:RequestedAmount")
        chosen = r.get("Selected")
        missing = amount is None or (isinstance(amount, Real) and isnan(amount))
        requested = sem._number(amount)
        yield (
            i,
            *event,
            sem._identifier(r.get("case:ApplicationType")),
            chosen if type(chosen) is bool else None,
            sem._number(r.get("NumberOfTerms")),
            requested,
            int(not missing and requested is None),
        )


def evaluate(rows):
    """Query one application. Show recorded paths even for unresolved indicators."""
    rows = list(rows)
    events = sem.normalize(rows)
    results = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(_SCHEMA + _EXTRA)
        db.executemany(
            "INSERT INTO raw VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", _facts(rows, events)
        )
        db.executescript(_INDEX + _CHECKS)
        for code, (query, *args) in _QUERIES.items():
            params = dict(zip(("trigger", "other", "direction"), args))
            params.update(code=code, window=30 * 86_400 * 10**9)
            anchors = []
            for index, witness, origin, owner, result in db.execute(query, params):
                if index is None:
                    continue
                state, reason = result.split("/")
                path = tuple(events[i] for i in (origin, witness) if i is not None)
                if code == "R06" and owner:
                    refusals = db.execute(
                        "SELECT i FROM linked WHERE act='O_Refused' AND owner=? "
                        "AND t<? AND link_issue IS NULL ORDER BY t,eid",
                        (owner, events[index].t),
                    )
                    path += tuple(events[r[0]] for r in refusals)
                anchors.append(sem.packet(events[index], state, reason, path, owner))
                db.execute("INSERT INTO outcomes VALUES (?,?)", (code, state))
            empty = UNK if not events or code == "R20" else OFF
            state, _ = db.execute(_AGGREGATE, {"code": code, "empty": empty}).fetchone()
            results[code] = sem.render(code, anchors, state, scope=SCOPES[code])
    return results


def _paths(paths):
    return sorted(tuple(sorted(path)) for path in paths)


def audit(logs):
    """Score independently generated SQL projections against v5.5, never legal gold."""
    predicted = {cid: evaluate(rows) for cid, rows in logs.items()}
    from v52.controls import visible
    from v55.policy import assess

    counts = {k: Counter() for k in SCOPES}
    for cid, rows in logs.items():
        view = visible(rows)
        result = assess(view)
        identifiers = {
            uid: view[item["visible_row"] - 1].get("EventID")
            for uid, item in result["event_index"].items()
        }
        for code, item in predicted[cid].items():
            counter = counts[code]
            state = result["decisions"][code]
            counter["pairs"] += 1
            counter["same_state"] += item["state"] == state
            counter["both_inactive"] += item["state"] == state == OFF
            counter["both_decisive"] += item["state"] in (YES, NO) and state in (
                YES,
                NO,
            )
            counter["opposite"] += {item["state"], state} == {YES, NO}
            if state not in (YES, NO) or item["state"] != state:
                continue
            counter["same_decisive"] += 1
            sql_paths = [a["evidence"] for a in item["facets"]["anchors"]]
            kg_paths = [
                [identifiers[uid] for uid in p]
                for p in result["details"][code]["citations"]
            ]
            if all(all(path) and path for path in kg_paths) and sql_paths and kg_paths:
                counter["same_witness_sets"] += _paths(kg_paths) == _paths(sql_paths)
            if code in {"R14", "R18", "R19"}:
                origins = {
                    r.get("EventID") for r in rows if r["concept:name"] == sem.CREATE
                }
                expected = sorted(
                    e for path in kg_paths for e in path if e and e in origins
                )
                actual = sorted(
                    a["owner"] for a in item["facets"]["anchors"] if a["owner"]
                )
                counter["same_owner"] += bool(actual) and expected == actual
    total = Counter()
    for row in counts.values():
        total.update(row)
    return {
        "total": dict(total),
        "by_rule": {k: dict(row) for k, row in counts.items()},
        "scopes": dict(SCOPES),
        "reference": "v55_technical_only",
    }
