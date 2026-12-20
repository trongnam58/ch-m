"""Internal audit policy. Conditional inferences never become viewer authorizations."""
from dataclasses import dataclass

from v5.graph import CREATE, catalog
from v66.bounds import Projection, GAP, POS, NEG
from v66.policy import classify as baseline
from .matching import Evidence, consensus


@dataclass(frozen=True)
class Assessment:
    projected: str
    open_inventory: str
    original_reason: str
    n_origins: int
    once: Evidence | None = None
    repeated: Evidence | None = None

    @property
    def gap(self):
        return self.once is not None

    @property
    def conditional(self):
        if not self.gap:
            return self.open_inventory
        # The relaxed family includes every single-dispatch assignment.
        # Require the smaller family to be feasible too.
        if self.once.label == self.repeated.label:
            return self.repeated.label
        return GAP

    @property
    def reason(self):
        if not self.gap:
            return "unchanged"
        if self.once.label == GAP:
            return self.once.reason
        if self.repeated.label == GAP:
            return "depends_on_single_dispatch"
        return "inventory_consensus"


def classify(events, code, text=""):
    """Evaluate two explicitly conditional projections, preserving the open result."""
    observed, prior = baseline(events, code, text)
    trace = Projection(events)
    base = (observed.label, prior.label, prior.reason, len(trace.by[CREATE]))
    if prior.label != GAP or observed.label not in (POS, NEG):
        return Assessment(*base)
    rule = catalog().get(code)
    return Assessment(*base, consensus(trace, rule, observed.label),
                      consensus(trace, rule, observed.label, repeat=True))
