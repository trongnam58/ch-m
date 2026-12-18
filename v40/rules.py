"""Retrospective BPIC controls on one trace, with source evidence.

R03, R06, R11, R21 and R22 have additional object constraints compared
with their application-level counterparts. R25, R29 and R30 are technical
probes. A completed workflow task cannot establish the contents of a call.
The separate support layer handles open-world uncertainty.
"""

from collections import defaultdict

from v38 import model as m
from v38.engine import result
from v39 import bridge

CODES = ("R03", "R06", "R08", "R11", "R21", "R22", "R25", "R29", "R30")
REFUSED = "O_Refused"
TERMINAL = {REFUSED, m.ACCEPT, m.CANCEL}
REQUEST = "case:RequestedAmount"
FILES = "W_Call incomplete files"
CONTACT = "W_Call after offers"
LIMIT = 30 * m.DAY


def _proof(anchor, owner, path, status, reason, witness=None, request=None):
    return {
        "anchor": None if anchor is None else anchor.pos,
        "owner": owner,
        "path": [e.pos for e in path],
        "status": status,
        "reason": reason,
        "witness": None if witness is None else witness.pos,
        "requests": [request] if request else [],
    }


def _review(anchor, owner, path, why):
    status = "CONFLICT" if why.startswith("resolve_") else "UNKNOWN"
    return _proof(anchor, owner, path, status, why, request=why)


def _strongest(problems):
    return next((x for x in problems if x.startswith("resolve_")), problems[0])


class _Trace:
    def __init__(self, rows):
        # Reuse the pinned typed projection, namespace validation and exact
        # duplicate handling used by the pending-decision checks.
        self.nodes = bridge._nodes(rows)
        self.raw = {row["_position"]: row for row in rows}
        self.activity = defaultdict(list)
        self.ids = defaultdict(list)
        for e in self.nodes:
            self.activity[e.act].append(e)
            if e.eid:
                self.ids[e.eid].append(e)
        self.origins = self.activity[m.CREATE]

    def number(self, e, field):
        return bridge._number(self.raw[e.pos].get(field))

    def issue(self, e, deadline=None):
        if not e.eid:
            return "verify_identity"
        if (
            sum(
                deadline is None or x.ts is None or x.ts <= deadline
                for x in self.ids[e.eid]
            )
            > 1
        ):
            return "resolve_identity"
        if e.act == m.CREATE and e.owner not in (None, e.eid):
            return "resolve_creation_offer"
        if e.ts is None:
            return "verify_time"
        if e.life != "complete":
            return "verify_lifecycle"
        return None

    def source(self, e, deadline=None):
        """Recover the observed creation, without using prediction or flags."""
        if not e.owner:
            return None, "verify_offer_identity"
        candidates = [
            x
            for x in self.ids.get(e.owner, ())
            if deadline is None or x.ts is None or x.ts <= deadline
        ]
        if not candidates:
            return None, "locate_creation"
        if len(candidates) != 1 or candidates[0].act != m.CREATE:
            return None, "resolve_creation_identity"
        c = candidates[0]
        problem = self.issue(c, deadline) or self.issue(e, deadline)
        if not problem:
            if c.ts == e.ts:
                problem = "verify_creation_time"
            elif c.ts > e.ts:
                problem = "resolve_creation_time"
        return c, problem

    def accepted_chain(self, e):
        """Require one next instant, one event at it and a verified path."""
        unclear = "verify_adjacency"
        if e.ts is None or any(x.ts is None for x in self.nodes):
            return _review(e, e.owner, [e], unclear)
        if any(x != e and x.ts == e.ts for x in self.nodes):
            return _review(e, e.owner, [e], unclear)
        later = [x for x in self.nodes if x.ts > e.ts]
        if (
            not later
            or later[0].act != bridge.PENDING
            or (len(later) > 1 and later[1].ts == later[0].ts)
        ):
            return _review(e, e.owner, [e], unclear)
        pending = later[0]
        problem, a, c = bridge._traverse(self.nodes, pending)
        if problem or a != e:
            return _review(e, e.owner, [e], problem or "verify_acceptance")
        return _proof(
            e, e.owner, [c, e, pending], "SATISFIED", "adjacency_and_link", pending
        )

    def refusal(self, pending):
        problem, a, c = bridge._traverse(self.nodes, pending)
        path = [x for x in (pending, a, c) if x is not None]
        if problem:
            return _review(pending, a.owner if a else None, path, problem)
        same = []
        others = []
        uncertain = []
        for refused in self.activity[REFUSED]:
            if refused.ts is not None and refused.ts > pending.ts:
                continue
            _, issue = self.source(refused, pending.ts)
            if issue or refused.ts == pending.ts:
                uncertain.append(issue or "verify_refusal_order")
            elif refused.owner == a.owner:
                same.append(refused)
            else:
                others.append(refused)
        if same:
            return _proof(
                pending,
                a.owner,
                path + same,
                "CONFLICT",
                "same_offer_refused_before_pending",
                same[0],
                "resolve_terminal_events",
            )
        if uncertain:
            return _review(pending, a.owner, path + others, _strongest(uncertain))
        reason = (
            "other_offer_refused" if others else "no_observed_refusal_on_this_offer"
        )
        return _proof(
            pending,
            a.owner,
            path + others,
            "UNKNOWN",
            reason,
            request="verify_refusal_coverage",
        )

    def response(self, e, target, days=None, owner=None, path=None):
        """Existential response. An unresolved candidate cannot prove absence."""
        path = path or [e]
        issue = self.issue(e)
        if issue:
            return _review(e, owner, path, issue)
        problems = []
        for t in self.activity[target]:
            if target in (CONTACT, FILES) and t.life == "incomplete":
                continue
            if target == CONTACT and t.owner and t.owner != owner:
                continue
            if t.ts is not None and (
                t.ts < e.ts or days is not None and t.ts - e.ts > days * m.DAY
            ):
                continue
            issue = self.issue(t)
            if issue or t.ts == e.ts:
                problems.append(issue or "verify_response_order")
                continue
            return _proof(
                e,
                t.eid if target == m.CREATE else owner,
                path + [t],
                "SATISFIED",
                "creation_after_acceptance"
                if target == m.CREATE
                else "completed_workflow_task",
                t,
            )
        if problems:
            return _review(e, owner, path, _strongest(problems))
        return _proof(
            e,
            owner,
            path,
            "VIOLATION",
            "no_matching_response_on_trace",
            request="verify_record_coverage",
        )

    def contact(self, e):
        """The task is at application level. Do not infer a call-to-offer key."""
        c, problem = self.source(e)
        path = [e] if problem else [c, e]
        amount = self.number(e, REQUEST)
        if amount is None:
            return _review(e, e.owner, path, "obtain_requested_amount")
        if e.ts is not None and any(
            self.number(t, REQUEST) not in (None, amount)
            for t in self.nodes
            if t.ts is not None and t.ts <= e.ts
        ):
            return _review(e, e.owner, path, "resolve_requested_amount")
        if amount <= 0:
            return None
        if problem:
            return _review(e, e.owner, path, problem)
        return self.response(e, CONTACT, owner=e.owner, path=path)

    def cancellations(self, a):
        """One activation per offer still open immediately before cancellation."""
        # An unattributed earlier closure could belong to any apparent open
        # offer. Never turn loss of a terminal link into a positive trigger.
        possible_orphan = any(
            t.act in TERMINAL
            and (t.ts is None or a.ts is None or t.ts <= a.ts)
            and not any(origin.eid and origin.eid == t.owner for origin in self.origins)
            for t in self.nodes
        )
        for c in self.origins:
            if a.ts is not None and c.ts is not None and c.ts > a.ts:
                continue
            path = [c, a]
            issue = self.issue(a) or self.issue(c)
            if issue or c.ts == a.ts:
                for code in ("R11", "R22"):
                    yield (
                        code,
                        _review(a, c.eid, path, issue or "verify_activation_order"),
                    )
                continue
            ends = []
            issues = ["verify_terminal_owner"] if possible_orphan else []
            for t in self.nodes:
                if t.act not in TERMINAL or t.owner != c.eid:
                    continue
                _, problem = self.source(t)
                if problem or t.ts == a.ts:
                    issues.append(problem or "verify_cancel_order")
                else:
                    ends.append(t)
            if any(t.ts < a.ts for t in ends):
                continue
            for code, limit in (("R11", None), ("R22", LIMIT)):
                cancel = next(
                    (
                        t
                        for t in ends
                        if t.act == m.CANCEL and (limit is None or t.ts - a.ts <= limit)
                    ),
                    None,
                )
                if issues:
                    point = _review(a, c.eid, path, _strongest(issues))
                elif cancel:
                    point = _proof(
                        a,
                        c.eid,
                        path + [cancel],
                        "SATISFIED",
                        "cancel_after_application",
                        cancel,
                    )
                else:
                    point = _review(a, c.eid, path, "verify_open_offer")
                yield code, point

    def monthly_cost(self, c):
        issue = self.issue(c)
        amount = self.number(c, "MonthlyCost")
        if issue or amount is None:
            return _review(c, c.eid, [c], issue or "obtain_monthly_cost")
        if amount <= 0:
            return _proof(
                c,
                c.eid,
                [c],
                "VIOLATION",
                "nonpositive_monthly_cost",
                c,
                "verify_monthly_cost",
            )
        return _proof(c, c.eid, [c], "SATISFIED", "positive_monthly_cost", c)

    def terms(self):
        """R30 is existential at application level, not universal per offer."""
        problems = []
        for c in self.origins:
            terms = self.number(c, "NumberOfTerms")
            issue = self.issue(c)
            if issue or terms is None:
                problems.append(issue or "obtain_number_of_terms")
            elif terms > 0:
                return _proof(None, None, [c], "SATISFIED", "positive_terms_exist", c)
        if problems:
            return _review(None, None, [], _strongest(problems))
        return _proof(
            None,
            None,
            [],
            "VIOLATION",
            "no_positive_terms_on_trace",
            request="verify_record_coverage",
        )


def evaluate(rows, channel="mail_and_online"):
    """Evaluate technical trace conditions. Open-world support is a separate decision."""
    trace = _Trace(list(rows))
    sends = m.activities(m.SENT, channel)
    out = {k: [] for k in CODES}
    for e in trace.nodes:
        if e.act == m.ACCEPT:
            out["R03"].append(trace.accepted_chain(e))
        elif e.act == bridge.PENDING:
            out["R06"].append(trace.refusal(e))
        elif e.act == "A_Accepted":
            out["R08"].append(trace.response(e, m.CREATE))
        elif e.act == "A_Cancelled":
            for code, p in trace.cancellations(e):
                out[code].append(p)
        elif e.act == m.CREATE:
            out["R21"].append(trace.monthly_cost(e))
        elif e.act == "A_Validating":
            out["R25"].append(trace.response(e, FILES, 30))
        elif e.act in sends:
            item = trace.contact(e)
            if item is not None:
                out["R29"].append(item)
    if trace.nodes:
        out["R30"].append(trace.terms())
    return {k: result(items) for k, items in out.items()}
