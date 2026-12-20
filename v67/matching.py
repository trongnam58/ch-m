"""Enumerate admissible assignments of anonymous events to observed offer origins.

The hypothesis is local to a trace, never an assertion that the export is complete.
Only the creation, registration, dispatch and terminal roles participate. Arbitrary
attribute copies, Selected, Accepted and the answer to the query cannot select links.
"""
from dataclasses import dataclass

from v5.graph import ACT, CREATE, CREATED, SENT, ONLINE, TERMINAL, PENDING
from v66.bounds import Projection, NO, MAYBE, YES, guard, POS, NEG, GAP


class IncompleteSearch(Exception):
    """No conclusion may be drawn from a prefix of the search."""


@dataclass
class Budget:
    remaining: int = 50_000

    def step(self):
        self.remaining -= 1
        if self.remaining < 0:
            raise IncompleteSearch


def assignments(domains, budget, *, distinct=True):
    """Enumerate all left-total matchings. An empty left side has one matching."""
    order = sorted(domains, key=lambda i: len(domains[i]))
    chosen = {}

    def visit(k):
        budget.step()
        if k == len(order):
            yield chosen.copy()
            return
        event = order[k]
        for origin in domains[event]:
            if distinct and origin in chosen.values():
                continue
            chosen[event] = origin
            yield from visit(k + 1)
            del chosen[event]

    yield from visit(0)


class Inventory:
    """A bounded four-role model. Unused process activities remain in the time DAG."""
    def __init__(self, trace, rule):
        self.trace = trace
        self.query = frozenset((rule.a, rule.b))
        self.origins = trace.by[CREATE]
        self.registrations = trace.by[CREATED]
        self.dispatches = trace.by[SENT] + trace.by[ONLINE]
        self.ends = [i for i, row in enumerate(trace.rows) if row[ACT] in TERMINAL]

    def reject(self):
        n = len(self.origins)
        if not n or n != len(self.registrations) or n != len(self.ends):
            return "unbalanced_inventory"
        if n > 6 or len(self.dispatches) > 12:
            return "size_limit"
        roles = self.origins + self.registrations + self.dispatches + self.ends
        if any(self.trace.times[i] is None for i in roles):
            return "time_missing"
        # A separate, identified export must use its explicit identity policy.
        if any(self.trace.rows[i].get("OfferID") is not None
               or self.trace.rows[i].get("EventID") is not None for i in roles):
            return "identified_export"
        return None

    def possible(self, i, j):
        # Never prune a world using the temporal predicate under test. In
        # particular, no deadlines, adjacency, channel preference or guards here.
        kinds = frozenset((self.trace.rows[i][ACT], self.trace.rows[j][ACT]))
        return kinds == self.query or self.trace.before(i, j) != NO

    def worlds(self, budget, *, repeat=False):
        if self.reject():
            return
        domains = {e: [c for c in self.origins if self.possible(c, e)] for e in self.ends}
        identity = {c: c for c in self.origins}
        for ends in assignments(domains, budget):
            close = {c: e for e, c in ends.items()}

            def candidates(events):
                return {i: [c for c in self.origins if self.possible(c, i)
                            and self.possible(i, close[c])] for i in events}

            created = candidates(self.registrations)
            sent = candidates(self.dispatches)
            for reg in assignments(created, budget):
                for delivery in assignments(sent, budget, distinct=not repeat):
                    yield identity | ends | reg | delivery


class BoundTrace(Projection):
    """Reuse v6.6 temporal and guard semantics with one complete latent mapping."""
    def __init__(self, trace, links):
        self.rows, self.times, self.by = trace.rows, trace.times, trace.by
        self.links = links

    def linked(self, i, j):
        if i not in self.links or j not in self.links:
            return MAYBE
        return YES if self.links[i] == self.links[j] else NO

    def possible_origins(self, i):
        return {self.links[i]} if i in self.links else set()

    def pending_guard(self, anchor, rule):
        # On a complete inventory any qualifying accepted offer must have a
        # qualifying creation before pending. Unknown time/guard keeps it open.
        viable = any(self.before(i, anchor) != NO and guard(self.rows[i], rule.guard) != NO
                     for i in self.by[CREATE])
        if not viable:
            return NO
        return super().pending_guard(anchor, rule)


@dataclass(frozen=True)
class Evidence:
    label: str
    reason: str
    yes: int = 0
    no: int = 0
    unknown: int = 0

    @property
    def worlds(self):
        return self.yes + self.no + self.unknown


def consensus(trace, rule, projected, *, repeat=False, budget=None):
    """Require feasible, exhausted search, unanimity and agreement with the trace."""
    if rule is None or not rule.b or projected not in (POS, NEG):
        return Evidence(GAP, "out_of_scope")
    if any(k.startswith("W_") for k in (rule.a, rule.b)):
        return Evidence(GAP, "completion_unobserved")
    roles = {CREATE, CREATED, SENT, ONLINE} | TERMINAL
    pending = rule.a == CREATE and rule.b == PENDING and rule.guard
    if not (pending or {rule.a, rule.b} <= roles):
        return Evidence(GAP, "out_of_scope")
    inv = Inventory(trace, rule)
    problem = inv.reject()
    if problem:
        return Evidence(GAP, problem)
    counts = {POS: 0, NEG: 0, GAP: 0}
    try:
        for links in inv.worlds(budget or Budget(), repeat=repeat):
            verdict = BoundTrace(trace, links).evaluate(rule, robust=True).label
            counts[verdict if verdict in counts else GAP] += 1
    except IncompleteSearch:
        return Evidence(GAP, "search_limit")
    yes, no, unknown = counts[POS], counts[NEG], counts[GAP]
    if not (yes or no or unknown):
        return Evidence(GAP, "no_feasible_mapping")
    if unknown:
        reason = "unresolved_in_mapping"
    elif yes and no:
        reason = "mapping_disagreement"
    elif not counts[projected]:
        reason = "trace_mapping_conflict"
    else:
        return Evidence(projected, "inventory_consensus", yes, no, unknown)
    return Evidence(GAP, reason, yes, no, unknown)
