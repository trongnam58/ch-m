"""Boundary between private trace analysis and existing event-level disclosures."""
from v5.graph import CASE, identifier
from v60 import RULES
from v60.policy import Grant
from v65.service import ask as ask_case
from .bounds import SKIP, GAP
from .policy import classify


def summary(rows,base,code,text=""):
    """Return status only to a trusted P2 viewer. Never send row offsets as citations."""
    if (not rows or not isinstance(base,Grant) or base.level(base.case)!="P2"
            or any(e.get(CASE)!=base.case for e in rows)):
        return {"kind":"withheld"}
    if code not in RULES:
        return {"kind":"withheld"}
    # This new whole-trace summary has no standing disclosure permission.
    # It requires a complete, unambiguous view. The benchmark is server-only.
    ids = [identifier(e.get("EventID")) for e in rows]
    if (not all(ids) or len(set(ids))!=len(ids) or not set(ids)<=base.events):
        return {"kind":"withheld"}
    observed,conservative = classify(rows,code,text)
    if observed.label==SKIP:
        return {"kind":"withheld"}
    return dict(kind="trace_status",rule=code,label=observed.label,
                stable=conservative.label not in (GAP,SKIP),legal_verdict=None)


__all__ = ["ask_case","summary"]
