"""Fixed integrity checks on one visible log, and the SQL + checks baseline.

integrity() names the atoms the log itself contradicts, plus atoms a direct check
covered. It uses no mined knowledge and no labels.
"""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import pandas as pd

from v5.graph import ACT, CREATE, TIME, identifier
from v52.controls import timestamp

from .assumptions import BINARY, COMPLETE, LINKED, TIMED, UNIQUE, UNK, VALUED, atom

CASE_FIELDS = ("case:RequestedAmount", "case:ApplicationType", "case:LoanGoal")
CONTRACTS = Path(__file__).resolve().parents[1] / "v37" / "contracts.json"


def _signature(row):
    return json.dumps(
        {k: str(v) for k, v in row.items() if k != "_position"}, sort_keys=True
    )


def _missing(value):
    try:
        return value is None or bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _duplicates(rows):
    content, members = defaultdict(set), defaultdict(set)
    for r in rows:
        eid = identifier(r.get("EventID"))
        if eid is not None:
            content[eid].add(_signature(r))
            members[eid].add(r[ACT])
    return {a for eid, s in content.items() if len(s) > 1 for a in members[eid]}


def integrity(rows):
    """(refuted, tested) atoms from direct checks of one view."""
    refuted = {atom(UNIQUE, a) for a in _duplicates(rows)}
    created = {}
    for r in rows:
        t = timestamp(r.get(TIME))
        if t is None:
            refuted.add(atom(TIMED, r[ACT]))
        elif r[ACT] == CREATE:
            eid = identifier(r.get("EventID"))
            created[eid] = min(t, created.get(eid, t))
    for r in rows:
        act = r[ACT]
        if not act.startswith("O_") or act == CREATE:
            continue
        oid = identifier(r.get("OfferID"))
        start, t = created.get(oid), timestamp(r.get(TIME))
        if oid is None:
            refuted.add(atom(LINKED, act))
        elif start is None:
            # The event names an offer whose creation is not in view.
            refuted |= {atom(LINKED, act), atom(COMPLETE, CREATE)}
        elif t is not None and start > t:
            refuted |= {atom(LINKED, act), atom(TIMED, act), atom(TIMED, CREATE)}
    tested = set()
    for field in CASE_FIELDS:
        seen = [str(r[field]) for r in rows if field in r and not _missing(r[field])]
        if len(set(seen)) > 1:
            refuted.add(atom(VALUED, field))
        elif len(seen) > 1:
            tested.add(atom(VALUED, field))
    return frozenset(refuted), frozenset(tested)


@lru_cache(maxsize=1)
def footprints():
    """Rule footprints as in the v3.7 contracts (activities plus explicit trigger)."""
    raw = json.loads(CONTRACTS.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("contracts", raw.get("rules", raw))
    if isinstance(items, dict):
        items = [dict(code=k, **v) for k, v in items.items()]
    out = {}
    for r in items:
        acts = {r["a"], r["b"]} - {None}
        if r["trigger"] not in ("either", "trace"):
            acts.add(r["trigger"])
        out[r["code"]] = frozenset(acts)
    return out


def _timed(row):
    return not _missing(row.get(TIME))


def suspect_activities(rows):
    """Baseline checks: conflicting duplicate IDs, missing time, broken offer link."""
    bad = set(_duplicates(rows))
    bad |= {r[ACT] for r in rows if not _timed(r)}
    created = {}
    for r in rows:
        if r[ACT] == CREATE and _timed(r):
            created.setdefault(r.get("EventID"), r[TIME])
    for r in rows:
        act, oid = r[ACT], r.get("OfferID")
        if act.startswith("O_") and act != CREATE and not _missing(oid):
            start = created.get(oid)
            if start is None or (_timed(r) and start >= r[TIME]):
                bad |= {act, CREATE}
    return bad


def sql_checked(verdicts, rows):
    """SQL + checks: withhold a binary verdict when its footprint is suspect."""
    bad = suspect_activities(rows)
    foot = footprints()
    return {
        k: UNK if v in BINARY and foot[k] & bad else v for k, v in verdicts.items()
    }
