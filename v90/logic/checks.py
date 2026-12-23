"""Fixed integrity checks on one visible log.

integrity() names the atoms the log itself contradicts, plus atoms a direct check
covered. It uses no mined knowledge and no labels.
"""

import json
from collections import defaultdict

import pandas as pd

from ..core.graph import ACT, CREATE, TIME, identifier
from ..core.sql import timestamp
from .assumptions import COMPLETE, LINKED, TIMED, UNIQUE, VALUED, atom

CASE_FIELDS = ("case:RequestedAmount", "case:ApplicationType", "case:LoanGoal")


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


