"""Conditional statements about the permitted graph only. No reference lookups."""

from research.bpic86_limits.probe import LOCAL, conditional
from research.bpic86_limits.robust import impossible


def candidates(case):
    """Require failure even after relaxation of offer assignment for local dispatch."""
    return {
        k: v
        for k, v in conditional(case).items()
        if k not in LOCAL or impossible(case.graph, k)
    }
