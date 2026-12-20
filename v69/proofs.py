"""Proofs under arbitrary omissions. Never use labels or predicted answers here."""
from dataclasses import dataclass

from v5.graph import CREATE
from v66.bounds import YES, NO, POS, NEG, GAP, guard
from v68.evidence import Support, certificate as previous

CASE_FIELDS = frozenset(("case:ApplicationType", "case:RequestedAmount"))
TEMPORAL = {"Response", "Precedence", "Chain Response", "Chain Precedence"}
PROHIBITIONS = {"Not Precedence", "Not Response", "Not Co-Existence"}


def all_costs(rule):
    # This is the stronger policy already used in v6.6.robust and v6.8.
    return bool(rule and rule.template == "Existence" and rule.a == CREATE
                and rule.guard and rule.guard[0] == "MonthlyCost")


def fixed_guard_false(rows, condition):
    """Require a declared case field plus typed, nonmissing, consistent values."""
    if not rows or not condition or condition[0] not in CASE_FIELDS:
        return False
    key = condition[0]
    first = rows[0].get(key)
    if key == "case:ApplicationType" and (not isinstance(first, str) or not first.strip()):
        return False
    return (guard(rows[0], condition) == NO and
            all(type(row.get(key)) is type(first) and row.get(key) == first for row in rows))


def certificate(t, rule, *, fixed_case=False, catalog_cost=False):
    """Primary mode: no constraints on missing events beyond case membership."""
    if all_costs(rule):
        # The catalog's existential predicate and the deployment policy have
        # opposite monotone directions. No proof can mix these quantifiers.
        target = YES if catalog_cost else NO
        for i in t.by[rule.a]:
            if guard(t.rows[i], rule.guard) == target:
                if catalog_cost:
                    return Support(POS, "existential_cost_witness", ((i,),))
                return Support(NEG, "universal_cost_counterexample", ((i,),))
        return Support(reason="unseen_creation_may_change_cost")
    proof = previous(t, rule)
    if proof.label != GAP or not fixed_case or not rule:
        return proof
    if fixed_guard_false(t.rows, rule.guard):
        if rule.template == "Existence":
            return Support(NEG, "invariant_case_blocks_witness", ((0,),))
        if rule.template == "Response":
            return Support(POS, "invariant_case_disables_trigger", ((0,),))
    return proof


@dataclass(frozen=True)
class Sensitivity:
    observed: str
    alternative: str
    mechanism: str
    upper_bound: int = 0


def sensitivity(t, r, proof):
    """A constructive ambiguity check for the pinned case-level rule language.

    Missing observations can be inserted anywhere. It uses only symbolic roles
    and counts, never materializes or scores an additional trace. Bounds are
    sufficient numbers of missing rows, not estimates of actual omissions.
    """
    if not r:
        return Sensitivity(GAP, GAP, "outside_catalog")
    obs = t.evaluate(r, robust=all_costs(r)).label
    if proof.label != GAP:
        if proof.label != obs:
            raise ValueError("Proof disagrees with the requested quantifier")
        return Sensitivity(obs, GAP, "certified")
    unknown = Sensitivity(obs, GAP, "not_analyzed")
    if obs not in (POS, NEG) or any(v is None for v in t.times):
        return unknown
    if r.guard and (r.guard[1:] not in ((">", 0), ("==", True), ("==", "Limit raise"))):
        return unknown
    if all_costs(r):
        if obs == POS:
            return Sensitivity(obs, NEG, "add_failing_creation", 1)
        return unknown
    if r.template == "Existence" and obs == NEG:
        return Sensitivity(obs, POS, "add_satisfying_occurrence", 1)
    if r.a == r.b or not r.b:
        return unknown
    if r.template in PROHIBITIONS and obs == POS and not r.guard and not r.days:
        return Sensitivity(obs, NEG, "add_forbidden_pair", 2)
    if r.template not in TEMPORAL or (r.days is not None and r.days <= 0):
        return unknown
    reverse = r.template.endswith("Precedence")
    if obs == POS:
        # A new earliest right endpoint or last enabled left endpoint
        # cannot be covered by any of the recorded events.
        return Sensitivity(obs, NEG, "prepend_trigger" if reverse else "append_trigger", 1)
    anchors = t.by[r.b if reverse else r.a]
    if not anchors:
        return unknown
    # Give every existing trigger a fresh predecessor/successor. A witness
    # is not itself a trigger because the activities are distinct. For a
    # chain, a private time slot must exist next to each trigger.
    if r.template.startswith("Chain "):
        if any(abs(t.times[i] - x) <= 1 for i in anchors
               for j, x in enumerate(t.times) if i != j):
            return unknown
    return Sensitivity(obs, POS, "supply_predecessors" if reverse else "supply_responses",
                       len(anchors))
