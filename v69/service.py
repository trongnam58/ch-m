"""Only the unconditional certificate crosses the existing access gate."""
from v66.bounds import GAP
from v66.service import ask_case, summary as checked_summary
from .policy import classify


def summary(rows, base, code, text=""):
    if checked_summary(rows, base, code, text).get("kind") != "trace_status":
        return {"kind": "withheld"}
    a = classify(rows, code, text)
    return dict(kind="partial_trace", rule=code, prediction=a.prediction,
                prediction_reason=a.basis.reason,
                certificate=None if a.strict.label == GAP else a.strict.label,
                certificate_reason=a.strict.reason, legal_verdict=None)


__all__ = ["ask_case", "summary"]
