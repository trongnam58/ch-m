"""Case-level patterns in a partial observation, without reconstructing an inventory.

Support is a collection of distinct timestamped paths for observed triggers.
It is never an assertion that two rows have the same unobserved object ID.
"""
from dataclasses import dataclass

from v5.graph import (ACT, LIFE, CREATE, CREATED, ACCEPT, CANCEL, SENT, ONLINE,
                      PENDING, TERMINAL)
from v66.bounds import YES, NO, POS, NEG, GAP, guard

CALL = "W_Call after offers"
VALIDATE = "W_Validate application"
VALIDATING = "A_Validating"


@dataclass(frozen=True)
class Support:
    label: str = GAP
    reason: str = "insufficient_observations"
    # Private row offsets, never event IDs or permissions.
    paths: tuple = ()


class SearchLimit(Exception):
    pass


@dataclass
class Budget:
    left: int = 50_000

    def tick(self):
        self.left -= 1
        if self.left < 0:
            raise SearchLimit


def cover(domains, budget):
    """Find disjoint paths. Missing support and cutoffs must never mean violation."""
    if not domains or any(not d for d in domains):
        return None
    if len(domains) > 40:
        raise SearchLimit
    order = sorted(domains, key=len)

    def search(k, used):
        budget.tick()
        if k == len(order):
            return ()
        for path in order[k]:
            budget.tick()
            if used.isdisjoint(path):
                tail = search(k + 1, used.union(path))
                if tail is not None:
                    return (path,) + tail
        return None

    return search(0, set())


def recipe(rule):
    """Return observation roles and the two positions checked by the rule."""
    pair = (rule.a, rule.b)
    if pair in ((CREATE, CREATED), (CREATE, SENT), (CREATED, SENT)):
        channel = (SENT, ONLINE) if rule.b == CREATED else (SENT,)
        return ((CREATE,), (CREATED,), channel), (0 if rule.a == CREATE else 1,
                                                  1 if rule.b == CREATED else 2)
    if pair == (SENT, ACCEPT):
        return ((SENT,), ("O_Returned",), (ACCEPT,)), (0, 2)
    if pair == (SENT, CANCEL):
        return ((CREATED,), (SENT,), (CANCEL,)), (1, 2)
    if pair == (CREATE, PENDING) and rule.guard:
        return ((CREATE,), (ACCEPT,), (PENDING,)), (0, 2)
    if pair == (CALL, VALIDATING):
        return ((CALL,), (CALL,), (VALIDATE,), (VALIDATING,)), (1, 3)
    return None


def candidates(trace, rule, anchor, roles, endpoints, budget):
    a, b = endpoints
    fixed = b if rule.template.endswith("Precedence") else a
    domains = [[anchor] if k == fixed else [i for name in names for i in trace.by[name]]
               for k, names in enumerate(roles)]

    def extend(path):
        if len(path) == len(roles):
            i, j = path[a], path[b]
            if (guard(trace.rows[i], rule.guard) == YES and
                    trace.before(i, j, rule.days, rule.template.startswith("Chain ")) == YES):
                yield path
            return
        for i in domains[len(path)]:
            budget.tick()
            if not path or trace.before(path[-1], i) == YES:
                yield from extend(path + (i,))

    return list(extend(()))


def pending_counterpattern(trace, rule):
    """A rival observation can support a negative prediction. Absence alone cannot."""
    for p in trace.by[PENDING]:
        before = [c for c in trace.by[CREATE] if trace.before(c, p) != NO]
        if not before:
            # Require a visible reversed sequence including its registration.
            for c in trace.by[CREATE]:
                for d in trace.by[CREATED]:
                    if trace.before(p, c) == trace.before(c, d) == YES:
                        return Support(NEG, "observed_reverse_order", ((p, c, d),))
        elif all(guard(trace.rows[c], rule.guard) == NO for c in before):
            for c in before:
                for x in trace.by[CANCEL]:
                    if trace.before(c, x) == trace.before(x, p) == YES:
                        return Support(NEG, "failed_guard_and_cancellation", ((c, x, p),))
    return Support(reason="missing_guarded_origin")


def support(trace, rule, *, limit=50_000):
    """Search only observed rows, without using a projected verdict or label."""
    if rule is None or rule.template not in ("Precedence", "Chain Precedence", "Response"):
        return Support(reason="no_pattern")
    spec = recipe(rule)
    if not spec:
        return Support(reason="no_pattern")
    if any(r.get("OfferID") is not None or r.get("EventID") is not None for r in trace.rows):
        return Support(reason="use_explicit_identity_policy")
    work = rule.a == CALL
    if work and any(trace.rows[i].get(LIFE) is not None for i in trace.by[CALL]):
        return Support(reason="use_explicit_lifecycle_policy")
    roles, endpoints = spec
    anchors = trace.by[rule.b if rule.template.endswith("Precedence") else rule.a]
    if not anchors:
        return Support(reason="no_observed_trigger")
    budget = Budget(limit)
    try:
        domains = [candidates(trace, rule, i, roles, endpoints, budget) for i in anchors]
        if rule.a == CREATE and rule.b == PENDING and any(not d for d in domains):
            return pending_counterpattern(trace, rule)
        if rule.a == SENT and rule.b in TERMINAL:
            # A dispatch cannot simultaneously support two competing outcomes.
            # A rival can reserve a dispatch only if its timing permits that use.
            for i, row in enumerate(trace.rows):
                if row[ACT] not in TERMINAL or row[ACT] == rule.b:
                    continue
                rivals = []
                for j in trace.by[SENT] + trace.by[ONLINE]:
                    budget.tick()
                    if trace.before(j, i) != NO:
                        rivals.append((j, i))
                if rivals:
                    domains.append(rivals)
        paths = cover(domains, budget)
    except SearchLimit:
        return Support(reason="search_limit")
    if not paths:
        return Support(reason="no_disjoint_paths")
    return Support(POS, "call_occurrences_only" if work else "disjoint_case_paths", paths)


def certificate(trace, rule):
    """Sufficient extension-invariant findings for the project's case-level controls.

    Existing rows, timestamps and recorded values are fixed. An arbitrary number
    of rows may have been omitted, including further triggers and witnesses.
    """
    if rule is None:
        return Support(reason="outside_control_catalog")
    # The robust cost policy quantifies over all creations. A single passing
    # offer cannot certify that stronger requirement under missing rows.
    if rule.template == "Existence" and rule.a == CREATE and rule.guard and rule.guard[0] == "MonthlyCost":
        return Support(reason="unseen_creation_may_change_cost")
    if rule.template == "Existence":
        for i in trace.by[rule.a]:
            if guard(trace.rows[i], rule.guard) == YES:
                return Support(POS, "observed_existential", ((i,),))
    if rule.template in ("Not Precedence", "Not Response", "Not Co-Existence"):
        for i in trace.by[rule.a]:
            for j in trace.by[rule.b]:
                if guard(trace.rows[i], rule.guard) != YES:
                    continue
                if (rule.template == "Not Co-Existence" or
                        trace.before(i, j, rule.days) == YES):
                    return Support(NEG, "observed_forbidden_pair", ((i, j),))
    return Support(reason="missing_rows_could_change_verdict")
