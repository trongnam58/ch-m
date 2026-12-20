"""Reuse the viewer gate. A prediction is never an access grant or proof."""
from v66.service import ask_case, summary as checked_summary
from v66.bounds import GAP
from .policy import classify


def summary(rows, base, code, text=""):
    gate = checked_summary(rows, base, code, text)
    if gate.get("kind") != "trace_status":
        return {"kind": "withheld"}
    result = classify(rows, code, text)
    return dict(kind="partial_trace", rule=code, prediction=result.prediction,
                certificate=None if result.proof.label == GAP else result.proof.label,
                certificate_reason=result.proof.reason, legal_verdict=None)


__all__ = ["ask_case", "summary"]
