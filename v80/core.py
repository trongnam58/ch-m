"""A single v5.5 decision path. No gold, proposed links or language output are inputs."""

from functools import cached_property
from math import isfinite

import pandas as pd

from v5 import neural
from v5.graph import ACT, CASE, LIFE, STAGES, TIME, check_link, key
from v5.symbolic import guard
from v52.controls import NO, OFF, UNK, YES
from v55 import policy
from v60.policy import Review
from v62.proof import obligations

STABLE = {YES: "stable_satisfaction", NO: "stable_violation"}


def minimal(groups, allowed, limit=4096):
    """All inclusion-minimal extra IDs for an AND of ORs of witness paths."""
    if not groups:
        return []
    frontier = {frozenset()}
    for group in groups:
        choices = {frozenset(path) - allowed for path in group if path}
        if not choices:
            return []
        if frozenset() in choices:
            continue
        reduced = set()
        for partial in sorted(frontier, key=lambda s: (len(s), sorted(s))):
            for choice in sorted(choices, key=lambda s: (len(s), sorted(s))):
                x = partial | choice
                if any(prev <= x for prev in reduced):
                    continue
                reduced = {prev for prev in reduced if not x < prev}
                reduced.add(x)
                if len(reduced) > limit:
                    raise OverflowError("Too many incomparable proof alternatives")
        frontier = reduced
    return sorted((sorted(x) for x in frontier), key=lambda x: (len(x), x))


def suggestions(g):
    """Retrospective ranking only. Never add an edge or change a proof."""
    result = []
    for e in g.events:
        if e.act not in STAGES or e.owner or g.issue(e):
            continue
        rank = neural.assess(g, e)
        if any(check_link(g, e, o) is not None for o in rank.ordered):
            raise ValueError("Infeasible neural link")
        result.append(
            {
                "event": e.uid,
                "reason": rank.reason,
                "ordered": [g.origin(o).uid for o in rank.ordered],
                "selected": [g.origin(o).uid for o in rank.selected],
                "evidence": False,
            }
        )
    return result


def certificate(g, code, decision):
    """Monotone technical predicate under insertion of consistent, distinct rows.

    No rewrites of trusted identities, fields or clocks. In particular a refusal
    on a different offer never certifies R06. Absence never certifies violation.
    """
    if decision not in STABLE:
        return []
    r = g.rules[code]
    left = [e for e in g.members(r.a) if not g.issue(e)]
    if code in ("R20", "R21"):
        expected = YES if code == "R20" else NO
        for a in left:
            value = a.values.get(r.guard[0])
            if (
                decision == expected
                and type(value) in (int, float)
                and isfinite(value)
                and guard(a, r) == (code == "R20")
            ):
                return [a.uid]
    if decision == NO and code in ("R02", "R10", "R18"):
        for a in left:
            for b in g.members(r.b):
                if g.issue(b) or (code != "R10" and a.time >= b.time):
                    continue
                if code == "R18" and (
                    a.eid != b.owner
                    or guard(a, r) is not False
                    or not isfinite(a.values[r.guard[0]])
                    or not policy.valid_dispatch(g, b)
                ):
                    continue
                return [a.uid, b.uid]
    return []


def counterexamples(g, record):
    """Replay one omitted activation per supported family on a disposable copy.

    A changed decision is a one-insertion witness of instability, not a new
    finding. No change or a search miss is never interpreted as a proof.
    """
    times = [e.time for e in g.events if e.time is not None]
    if not times:
        return {}
    base = [dict(e.values) for e in g.events]
    scope = {f: base[0][f] for f in ("source", "version") if f in base[0]}
    out = {}
    for code in ("R01", "R08", "R12", "R15", "R21"):
        if record["decisions"][code] != YES:
            continue
        rule = g.rules[code]
        first = code in ("R01", "R12", "R15")
        stamp = min(times) - 1000000000 if first else max(times) + 1000000000
        if not pd.Timestamp.min.value <= stamp <= pd.Timestamp.max.value:
            continue
        act = rule.b if first else rule.a
        eid = key("omission", code, g.revision)
        if eid in g.ids or eid in g.offers:
            continue
        extra = {
            **scope,
            CASE: g.case,
            "EventID": eid,
            ACT: act,
            LIFE: "complete",
            TIME: pd.Timestamp(stamp, tz="UTC").isoformat(),
        }
        if code == "R21":
            extra.update(MonthlyCost=0, OfferedAmount=1)
        observed = policy.assess([*base, extra], queue=False)["decisions"][code]
        if observed != YES:
            out[code] = {
                "hypothetical": True,
                "insertions": 1,
                "activity": act,
                "placement": "before" if first else "after",
                "replay": observed,
                "attributes": {"MonthlyCost": 0, "OfferedAmount": 1}
                if code == "R21"
                else {},
            }
    return out


class Case(Review):
    """Private graph. Export only a grant-scoped projection to a viewer."""

    def __init__(self, rows):
        super().__init__(rows)

    @cached_property
    def groups(self):
        # v6.2 enumerates alternative witnesses for five rules. Fail closed
        # on disagreement, rather than replacing a missing path by a shorter one.
        return obligations(self)

    def paths(self, code):
        decision = self.record["decisions"][code]
        if decision not in STABLE:
            return ()
        if decision == YES and code in ("R12", "R15", "R17", "R20", "R21"):
            return self.groups.get(code, ())
        if decision == NO:
            proof = certificate(self.graph, code, decision)
            return ((tuple(self.index[x].eid for x in proof),),) if proof else ()
        paths = self.record["details"][code]["citations"]
        if not all(
            path and all(not self.graph.issue(self.index[x]) for x in path)
            for path in paths
        ):
            return ()
        return tuple((tuple(self.index[x].eid for x in path),) for path in paths)

    def findings(self, *, probe=True):
        alternatives = counterexamples(self.graph, self.record) if probe else {}
        out = {}
        for code, state in self.record["decisions"].items():
            detail = self.record["details"][code]
            proof = certificate(self.graph, code, state)
            pending = self.record["pending"].get(code, {})
            status = (
                STABLE[state]
                if proof
                else "inactive"
                if state == OFF
                else "conflict"
                if state == policy.CONFLICT
                else "unresolved"
                if state == UNK
                else "recorded_only"
            )
            tasks = pending.get("tasks", [])
            requests = sorted({(t["action"], t["source"], t["target"]) for t in tasks})
            out[code] = {
                "decision": state,
                "observed": detail["observed"],
                "proof_status": status,
                "proof": proof,
                "alternative": alternatives.get(code),
                "scope": detail["scope"],
                "reasons": detail["reasons"],
                "trace_flag": pending.get("trace_flag", False),
                "requests": [
                    {"action": a, "source": s, "target": t} for a, s, t in requests
                ],
                "recovery": sorted({a for a, _, _ in requests}),
                "legal_verdict": None,
            }
        return out


def monitor(rows):
    if not rows:
        from v5.graph import catalog

        return {
            code: {
                "decision": UNK,
                "observed": UNK,
                "proof_status": "unresolved",
                "proof": [],
                "alternative": None,
                "scope": "empty_log",
                "reasons": ["missing_case"],
                "trace_flag": False,
                "requests": [
                    {
                        "action": "supplement",
                        "source": "case_log",
                        "target": "application",
                    }
                ],
                "recovery": ["supplement"],
                "legal_verdict": None,
            }
            for code in catalog()
        }
    return Case(rows).findings()
