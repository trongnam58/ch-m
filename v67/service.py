"""Viewer boundary. No inferred offer link or inferred ID can authorize a citation."""
from v66.service import ask_case, summary as original_summary

from .policy import classify


def summary(rows, base, code, text=""):
    result = original_summary(rows, base, code, text)
    if result["kind"] != "trace_status":
        return result
    assessment = classify(rows, code, text)
    return dict(result, open_inventory=assessment.open_inventory,
                conditional_inventory=assessment.conditional)


__all__ = ["ask_case", "summary"]
