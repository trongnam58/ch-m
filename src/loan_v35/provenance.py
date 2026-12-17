"""Scoped observations for coordinators only."""

from src.loan_v3.reasoning import timestamp
from src.loan_v33.provenance import SourceRows

from .evidence import assess, is_anchor, normalize

__all__ = ["SourceRows", "coordinator_note"]


def coordinator_note(case):
    """Never attach this to an experimental packet. Compute exclusions per anchor."""
    rows = [normalize(e) for e in case["events"]]
    full = {p.get("trigger"): p for p in case["assistance"]}
    dropped = [r["event_node"] for r in rows if not r["time"]]
    changes = []
    for a in rows:
        if not is_anchor(a):
            continue
        cutoff = timestamp(a["time"])
        if not dropped and cutoff is not None:
            continue
        node = a["event_node"]
        visible = (
            [a]
            if cutoff is None
            else [r for r in rows if r["time"] and timestamp(r["time"]) <= cutoff]
        )
        raw = next(p for p in assess(visible) if p["trigger"] == node)
        if raw["status"] != full[node]["status"] or cutoff is None:
            changes.append(
                {
                    "trigger": node,
                    "full": full[node]["status"],
                    "prefix": raw["status"],
                    "action": "verify_event_times",
                }
            )
    return {
        "undated_excluded": bool(dropped),
        "undated_nodes": dropped,
        "scope_changes": changes,
    }
