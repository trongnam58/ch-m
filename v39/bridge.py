"""Retrospective BPIC decision checks for one application and one source.

A_Pending has no reliable offer key. Demand one strictly prior completed
O_Accepted, then traverse its OfferID to the creating EventID. Flags from
the creation record never select the path. They may encode final state.
"""

import sqlite3
from collections import Counter
from math import isfinite
from numbers import Integral, Real
from typing import NamedTuple

import pandas as pd

from src.loan_v3 import d4
from v37 import policy
from v38.engine import result

CODES = ("R14", "R17", "R19")
PENDING = "A_Pending"
_INCOMPLETE = {"schedule", "start", "resume", "suspend", "ate_abort"}


def _guards():
    catalog = policy.catalog()
    fields = {}
    for code in CODES:
        rule = catalog[code]
        if (rule.a, rule.b, rule.template, rule.days) != (
            d4.CREATE,
            PENDING,
            "Precedence",
            None,
        ):
            raise ValueError("Unsupported decision path")
        fields[code] = rule.guard
    if fields != {
        "R14": ("OfferedAmount", ">", 0),
        "R17": ("CreditScore", ">", 0),
        "R19": ("Selected", "==", True),
    }:
        raise ValueError("Unrecognized decision predicates")
    return {k: v[0] for k, v in fields.items()}


FIELDS = _guards()


class _Node(NamedTuple):
    pos: int
    act: str
    ts: int | None
    eid: str | None
    owner: str | None
    life: str
    amount: float | None
    score: float | None
    selected: bool | None
    accepted: bool | None


def _id(value):
    if not isinstance(value, str) or value.strip().lower() in (
        "",
        "nan",
        "<na>",
        "none",
        "null",
    ):
        return None
    return value.strip()


def _time(value):
    if not pd.api.types.is_scalar(value) or pd.isna(value):
        return None
    try:
        stamp = pd.Timestamp(value)
        return stamp.value if stamp.tzinfo is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def _number(value):
    if isinstance(value, Real) and not pd.api.types.is_bool(value):
        try:
            x = float(value)
        except OverflowError:
            return None
        if isfinite(x):
            return x
    return None


def _flag(value):
    return bool(value) if pd.api.types.is_bool(value) else None


def _identity(value):
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return None
    return type(value).__name__, repr(value)


def _nodes(events):
    """Common, typed physical observations. Collapse only exact identified copies."""
    events = list(events)
    for key in (d4.CASE, "source", "version"):
        if any(key in row for row in events):
            values = {_id(row.get(key)) for row in events}
            if len(values) != 1 or None in values:
                raise ValueError("Expected one application, source and version")
    positions = [row["_position"] for row in events]
    if any(
        not isinstance(p, Integral) or isinstance(p, bool) or not 0 <= p < 2**63
        for p in positions
    ) or len(set(positions)) != len(events):
        raise ValueError("Expected distinct nonnegative source positions")
    counts = Counter(_id(e.get("EventID")) for e in events)
    seen = set()
    out = []
    for row in sorted(events, key=lambda r: r["_position"]):
        eid = _id(row.get("EventID"))
        if eid and counts[eid] > 1:
            sig = frozenset(
                (k, _identity(v)) for k, v in row.items() if k != "_position"
            )
            if sig in seen:
                continue
            seen.add(sig)
        activity = _id(row.get(d4.ACT))
        if not activity:
            raise ValueError("Missing activity")
        life = (_id(row.get(d4.LIFE)) or "").lower()
        if life in _INCOMPLETE:
            life = "incomplete"
        elif life != "complete":
            life = "unknown"
        out.append(
            _Node(
                int(row["_position"]),
                activity,
                _time(row.get(d4.TIME)),
                eid,
                _id(row.get("OfferID")),
                life,
                _number(row.get(FIELDS["R14"])),
                _number(row.get(FIELDS["R17"])),
                _flag(row.get(FIELDS["R19"])),
                _flag(row.get("Accepted")),
            )
        )
    return sorted(out, key=lambda e: (e.ts is None, e.ts or 0, e.pos))


def _traverse(nodes, p):
    """Prefix-local edges. Never infer time from a physical row position."""
    if p.ts is None:
        return "verify_pending_time", None, None
    visible = [e for e in nodes if e.ts is None or e.ts <= p.ts]
    by_id = {}
    for e in visible:
        if e.eid:
            by_id.setdefault(e.eid, []).append(e)
    if not p.eid:
        return "verify_pending_identity", None, None
    if len(by_id[p.eid]) != 1:
        return "resolve_pending_identity", None, None
    if p.life != "complete":
        return "verify_pending_lifecycle", None, None
    candidates = [e for e in visible if e.act == d4.ACCEPT]
    if any(e.eid and len(by_id[e.eid]) > 1 for e in candidates):
        return "resolve_acceptance_identity", None, None
    if any(e.life == "unknown" for e in candidates):
        return "verify_acceptance_lifecycle", None, None
    completed = [e for e in candidates if e.life == "complete"]
    if any(e.ts is None or e.ts == p.ts for e in completed):
        return "verify_acceptance_time", None, None
    if not completed:
        return "locate_completed_acceptance", None, None
    if len(completed) > 1:
        return "disambiguate_acceptances", None, None
    a = completed[0]
    if not a.eid or not a.owner:
        return "verify_acceptance_identity", a, None
    if p.owner and p.owner != a.owner:
        return "resolve_pending_offer", a, None
    matches = by_id.get(a.owner, [])
    if not matches:
        return "locate_creation", a, None
    if len(matches) > 1 or matches[0].act != d4.CREATE:
        return "resolve_creation_identity", a, None
    c = matches[0]
    if c.owner and c.owner != c.eid:
        return "resolve_creation_offer", a, c
    if c.life != "complete":
        return "verify_creation_lifecycle", a, c
    if c.ts is None or c.ts == a.ts:
        return "verify_creation_time", a, c
    if c.ts > a.ts:
        return "resolve_creation_time", a, c
    return None, a, c


def _points(p, reason, a, c, checks):
    path = [e.pos for e in (p, a, c) if e is not None]
    for k, value in zip(CODES, checks, strict=True):
        witness = None
        alerts = []
        if reason:
            state = "CONFLICT" if reason.startswith("resolve_") else "UNKNOWN"
            why = reason
            needs = [reason]
        else:
            if k == "R19":
                if c.selected is False:
                    alerts.append("selected_false_at_creation")
                if c.accepted is False:
                    alerts.append("accepted_false_at_creation")
            if value is None:
                state = "UNKNOWN"
                why = "missing_" + FIELDS[k]
                needs = ["obtain_" + FIELDS[k]]
            else:
                witness = c.pos
                state = "SATISFIED" if value else "VIOLATION"
                why = "same_accepted_offer" if value else "failed_" + FIELDS[k]
                needs = [] if value else ["verify_" + FIELDS[k]]
        yield (
            k,
            {
                "anchor": p.pos,
                "status": state,
                "witness": witness,
                "reason": why,
                "path": list(path),
                "owner": a.owner if a else None,
                "requests": needs,
                "alerts": alerts,
            },
        )


def evaluate(events):
    """Graph traversal and symbolic guards, using no externally supplied labels."""
    nodes = _nodes(events)
    panel = {k: [] for k in CODES}
    for p in nodes:
        if p.act != PENDING:
            continue
        reason, a, c = _traverse(nodes, p)
        checks = (
            (None, None, None)
            if reason
            else (
                None if c.amount is None else c.amount > 0,
                None if c.score is None else c.score > 0,
                c.selected,
            )
        )
        for code, item in _points(p, reason, a, c, checks):
            panel[code].append(item)
    return {k: result(v) for k, v in panel.items()}


# The relational control independently derives both the joins and predicate
# values. MIN(pos) below is read only after the unique-count check succeeds.
_QUERY = """
WITH visible AS (
 SELECT p.pos decision, p.ts deadline, e.*,
        COUNT(*) OVER (PARTITION BY p.pos,e.eid) copies
 FROM events p JOIN events e ON e.ts IS NULL OR e.ts<=p.ts OR e.pos=p.pos
 WHERE p.act='A_Pending'
),
candidates AS (
 SELECT decision,
        MAX(eid IS NOT NULL AND copies>1) collision,
        MAX(life='unknown') bad_life,
        MAX(life='complete' AND (ts IS NULL OR ts=deadline)) bad_order,
        COUNT(*) FILTER(WHERE life='complete') n,
        MIN(pos) FILTER(WHERE life='complete') accepted_pos
 FROM visible WHERE act='O_Accepted' GROUP BY decision
),
roots AS (
 SELECT decision,eid,COUNT(*) n,MIN(pos) created_pos
 FROM visible WHERE eid IS NOT NULL GROUP BY decision,eid
),
decisions AS (
 SELECT p.pos,p.ts,p.owner,x.accepted_pos,
    CASE
      WHEN p.ts IS NULL THEN 'verify_pending_time'
      WHEN p.eid IS NULL THEN 'verify_pending_identity'
      WHEN p.copies>1 THEN 'resolve_pending_identity'
      WHEN p.life!='complete' THEN 'verify_pending_lifecycle'
      WHEN x.collision THEN 'resolve_acceptance_identity'
      WHEN x.bad_life THEN 'verify_acceptance_lifecycle'
      WHEN x.bad_order THEN 'verify_acceptance_time'
      WHEN COALESCE(x.n,0)=0 THEN 'locate_completed_acceptance'
      WHEN x.n>1 THEN 'disambiguate_acceptances'
    END issue
 FROM visible p LEFT JOIN candidates x ON x.decision=p.pos
 WHERE p.pos=p.decision
),
links AS (
 SELECT p.pos,p.ts,a.pos ap,a.ts atime,o.created_pos,
    CASE
      WHEN p.issue IS NOT NULL THEN p.issue
      WHEN a.eid IS NULL OR a.owner IS NULL THEN 'verify_acceptance_identity'
      WHEN p.owner IS NOT NULL AND p.owner<>a.owner THEN 'resolve_pending_offer'
      WHEN o.n IS NULL THEN 'locate_creation'
      WHEN o.n>1 OR e.act!='O_Create Offer' THEN 'resolve_creation_identity'
    END issue
 FROM decisions p
 LEFT JOIN events a ON p.issue IS NULL AND p.accepted_pos=a.pos
 LEFT JOIN roots o ON o.decision=p.pos AND o.eid=a.owner
 LEFT JOIN events e ON e.pos=o.created_pos
)
SELECT l.pos,l.ap,c.pos,
  CASE
    WHEN l.issue IS NOT NULL THEN l.issue
    WHEN c.owner IS NOT NULL AND c.owner<>c.eid THEN 'resolve_creation_offer'
    WHEN c.life!='complete' THEN 'verify_creation_lifecycle'
    WHEN c.ts IS NULL OR c.ts=l.atime THEN 'verify_creation_time'
    WHEN c.ts>l.atime THEN 'resolve_creation_time'
  END, c.amount>0,c.score>0,c.selected=1
FROM links l LEFT JOIN events c ON l.issue IS NULL AND c.pos=l.created_pos
ORDER BY l.ts IS NULL,l.ts,l.pos
"""


def sql(events):
    """Independent SQL control sharing only typed input and proof formatting."""
    nodes = {e.pos: e for e in _nodes(events)}
    panel = {k: [] for k in CODES}
    db = sqlite3.connect(":memory:")
    try:
        db.execute("""CREATE TABLE events(pos INTEGER PRIMARY KEY,act TEXT,ts INTEGER,
                   eid TEXT,owner TEXT,life TEXT,amount REAL,score REAL,selected INTEGER,accepted INTEGER)""")
        db.executemany(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)", nodes.values()
        )
        for p, a, c, reason, *checks in db.execute(_QUERY):
            for code, item in _points(
                nodes[p], reason, nodes.get(a), nodes.get(c), checks
            ):
                panel[code].append(item)
    finally:
        db.close()
    return {k: result(v) for k, v in panel.items()}
