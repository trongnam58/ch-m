"""Temporal eligibility shared by ranking and fixed retrieval controls."""

from src.loan_v3 import d4
from src.loan_v3.reasoning import timestamp

from .evidence import is_anchor


def prior(row, cutoff):
    t = timestamp(row["time"])
    return (
        row["lifecycle"] == "complete"
        and t is not None
        and cutoff is not None
        and t < cutoff
    )


def latest_returns(events, cutoff):
    candidates = [
        e
        for e in events
        if e["activity"] == d4.RETURN and prior(e, cutoff) and e["offer_id"]
    ]
    if not candidates:
        return []
    latest = max(timestamp(e["time"]) for e in candidates)
    return [e for e in candidates if timestamp(e["time"]) == latest]


def competing(events):
    (anchor,) = (e for e in events if is_anchor(e))
    cutoff = timestamp(anchor["time"])
    owners = {
        e["offer_id"] or e["event_id"]
        for e in events
        if e["activity"] == d4.CREATE and prior(e, cutoff)
    }
    return len(owners - {None}) >= 2
