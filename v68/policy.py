"""Predictions for the annotated case and certificates for an open log are separate."""
from dataclasses import dataclass

from v5.graph import catalog
from v66.bounds import Projection, POS, NEG, GAP
from v66.policy import classify as observed_case
from .evidence import Support, support, certificate


@dataclass(frozen=True)
class Assessment:
    projected: str
    previous: str
    prediction: str
    basis: Support
    proof: Support

    @property
    def upgraded(self):
        return self.prediction != self.previous


def classify(events, code, text=""):
    # v6.6's open-inventory channel is the v6.7 comparator without its inventory
    # assumption. Its answers, including trace absence, are predictions only.
    observed, prior = observed_case(events, code, text)
    trace = Projection(events)
    rule = catalog().get(code)
    proof = certificate(trace, rule)
    basis = Support(prior.label, "retained_trace_prediction")
    if prior.label == GAP and observed.label in (POS, NEG):
        basis = support(trace, rule)
        if basis.label in (POS, NEG) and basis.label != observed.label:
            basis = Support(reason="pattern_conflicts_with_trace")
    return Assessment(observed.label, prior.label, basis.label, basis, proof)
