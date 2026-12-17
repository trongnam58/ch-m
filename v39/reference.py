"""Evaluation-only, retrospective specification for complete BPIC2017 decisions.

Map each pending decision to a unique earlier acceptance, then to the creation
identified by that acceptance. Evaluate the recorded attribute on this creation
only. A missing or ambiguous path is never an automatic negative. No IDs or
attributes of the reference trace are provided to link predictors.
"""

from collections import defaultdict
from math import isfinite
from numbers import Integral, Real

import pandas as pd

_CLOCK = "time:timestamp"
_ACTIVITY = "concept:name"
_FIELDS = {"R14": "OfferedAmount", "R17": "CreditScore", "R19": "Selected"}
_STATES = ("CONFLICT", "VIOLATION", "UNKNOWN", "SATISFIED")


def _stamp(x):
    if not pd.api.types.is_scalar(x) or pd.isna(x):
        return None
    try:
        d = pd.Timestamp(x)
        return d.value if d.tzinfo is not None else None
    except (ValueError, TypeError, OverflowError):
        return None


def _id(x):
    if not isinstance(x, str):
        return None
    key = x.strip()
    return None if key.casefold() in {"", "none", "null", "nan", "<na>"} else key


def _typed(value):
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return ("missing",)
    return type(value).__name__, repr(value)


def _source(events):
    records = list(events)
    positions = [r["_position"] for r in records]
    if any(
        not isinstance(p, Integral) or isinstance(p, bool) or not 0 <= p < 2**63
        for p in positions
    ) or len(set(positions)) != len(records):
        raise ValueError("Expected distinct integer row positions")
    for name in ("case:concept:name", "source", "version"):
        if any(name in r for r in records):
            values = {_id(r.get(name)) for r in records}
            if len(values) != 1 or None in values:
                raise ValueError("Mixed application or provenance")

    # Retain the lowest citation position for exact physical copies only.
    selected = []
    signatures = set()
    for row in sorted(records, key=lambda x: x["_position"]):
        if not _id(row.get(_ACTIVITY)):
            raise ValueError("Missing reference activity")
        if _id(row.get("EventID")):
            signature = frozenset(
                (k, _typed(v)) for k, v in row.items() if k != "_position"
            )
            if signature in signatures:
                continue
            signatures.add(signature)
        selected.append(
            {
                **row,
                "_position": int(row["_position"]),
                _ACTIVITY: row[_ACTIVITY].strip(),
            }
        )
    return selected


def _verdict(field, value):
    if field == "Selected":
        if not pd.api.types.is_bool(value):
            return "UNKNOWN"
        positive = bool(value)
    else:
        if not isinstance(value, Real) or pd.api.types.is_bool(value):
            return "UNKNOWN"
        try:
            if not isfinite(value):
                return "UNKNOWN"
        except OverflowError:
            return "UNKNOWN"
        positive = value > 0
    return "SATISFIED" if positive else "VIOLATION"


def _lifecycle(r):
    return str(r.get("lifecycle:transition", "")).strip().lower()


def _resolve(rows, pending):
    """Return the longest unambiguous identity path within the visible prefix."""
    path = [pending["_position"]]
    end = _stamp(pending.get(_CLOCK))
    decision_id = _id(pending.get("EventID"))
    if end is None or decision_id is None:
        return path, "UNKNOWN", None

    by_id = defaultdict(list)
    acceptance_ids = set()
    accepted = []
    undecidable = False
    for record in rows:
        when = _stamp(record.get(_CLOCK))
        if when is not None and when > end:
            continue
        event_id = _id(record.get("EventID"))
        by_id[event_id].append(record)
        if record.get(_ACTIVITY) != "O_Accepted":
            continue
        if event_id:
            acceptance_ids.add(event_id)
        state = _lifecycle(record)
        if state in {"schedule", "start", "resume", "suspend", "ate_abort"}:
            continue
        if state != "complete" or when is None or when == end:
            undecidable = True
        else:
            accepted.append(record)

    if len(by_id[decision_id]) != 1:
        return path, "CONFLICT", None
    if _lifecycle(pending) != "complete":
        return path, "UNKNOWN", None
    if any(len(by_id[identity]) > 1 for identity in acceptance_ids):
        return path, "CONFLICT", None
    if undecidable or len(accepted) != 1:
        return path, "UNKNOWN", None
    a = accepted[0]
    path.append(a["_position"])
    offer = _id(a.get("OfferID"))
    if not offer or not _id(a.get("EventID")):
        return path, "UNKNOWN", None
    if _id(pending.get("OfferID")) not in (None, offer) or len(by_id[offer]) > 1:
        return path, "CONFLICT", None
    if not by_id[offer]:
        return path, "UNKNOWN", None
    candidate = by_id[offer][0]
    if candidate[_ACTIVITY] != "O_Create Offer":
        return path, "CONFLICT", None
    path.append(candidate["_position"])
    if _id(candidate.get("OfferID")) not in (None, offer):
        return path, "CONFLICT", None
    creation = _stamp(candidate.get(_CLOCK))
    acceptance = _stamp(a[_CLOCK])
    if (
        _lifecycle(candidate) != "complete"
        or creation is None
        or creation == acceptance
    ):
        return path, "UNKNOWN", None
    if creation > acceptance:
        return path, "CONFLICT", None
    return path, None, candidate


def labels(events):
    """One application, with source citations. Score known binary states only."""
    rows = _source(events)
    decisions = [r for r in rows if r.get(_ACTIVITY) == "A_Pending"]
    decisions.sort(
        key=lambda r: (
            _stamp(r.get(_CLOCK)) is None,
            _stamp(r.get(_CLOCK)),
            r["_position"],
        )
    )
    anchor_sets = {k: [] for k in _FIELDS}
    for anchor in decisions:
        path, issue, source = _resolve(rows, anchor)
        for code, field in _FIELDS.items():
            status = issue or _verdict(field, source.get(field))
            anchor_sets[code].append(
                {
                    "anchor": path[0],
                    "witness": path[-1]
                    if status in {"SATISFIED", "VIOLATION"}
                    else None,
                    "path": list(path),
                    "status": status,
                }
            )
    report = {}
    for code, anchors in anchor_sets.items():
        observed = {a["status"] for a in anchors}
        result = next((s for s in _STATES if s in observed), "INACTIVE")
        report[code] = {"status": result, "anchors": anchors, "n": len(anchors)}
    return report
