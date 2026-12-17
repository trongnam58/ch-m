"""Technical evidence gates and joint, scoped document acquisition.

An observed trace result stays available even if admitting it to the supported
panel would require a completeness guarantee we do not have.
"""

from collections import defaultdict

from v38 import model as m

from . import PLAN


def anomalies(events):
    """Non-conclusive structural warnings. Never choose a new owner."""
    by_owner = defaultdict(lambda: defaultdict(set))
    for e in events:
        if e.owner and e.eid and e.life == "complete":
            by_owner[e.owner][e.act].add(e.eid)
    alerts = {}
    for owner, group in by_owner.items():
        flags = []
        if len(group[m.CREATED]) > 1:
            flags.append("multiple_created")
        if len(group[m.SENT] | group[m.ONLINE]) > 1:
            flags.append("multiple_dispatches")
        if len(group[m.ACCEPT] | group[m.CANCEL] | group["O_Refused"]) > 1:
            flags.append("multiple_terminal_events")
        if flags:
            alerts[owner] = flags
    return alerts


def gate(code, detail, alert=False, negative=False):
    status = detail["status"]
    if status in ("UNKNOWN", "CONFLICT", "INACTIVE"):
        return status
    if alert:
        return "UNKNOWN"
    if negative:
        return "UNKNOWN" if status == "SATISFIED" else status
    if code in ("R03", "R04"):
        return "UNKNOWN"
    if status == "VIOLATION":
        # An explicit failed guard is evidence. Failure to locate an event is not.
        if code in PLAN["bridge"] and detail.get("witness") is not None:
            return status
        if code == "R18" and detail.get("reason") == "nonpositive_terms":
            return status
        return "UNKNOWN"
    return status


def summarize(statuses):
    states = set(statuses)
    return next(
        (s for s in ("CONFLICT", "VIOLATION", "UNKNOWN", "SATISFIED") if s in states),
        "INACTIVE",
    )


def scoped(panel, events, checks=True):
    """Use the same missing-evidence policy for SQL and KG at the anchor level."""
    warnings = anomalies(events) if checks else {}
    owners = {e.pos: e.owner for e in events}
    out = {}
    for code, row in panel.items():
        out[code] = summarize(
            gate(code, a, owners[a["anchor"]] in warnings) for a in row["anchors"]
        )
    return out


def pending_alerts(events):
    return {
        e.pos: anomalies([x for x in events if x.time is not None and x.time <= e.time])
        for e in events
        if e.act == "A_Pending" and e.time is not None
    }


def pending_gate(code, detail, warnings):
    return gate(code, detail, detail.get("owner") in warnings.get(detail["anchor"], {}))


def corroboration(events):
    """Require an independent recorded return path when multiple creations exist.

    A path can corroborate, never repair the acceptance ID. Events after the
    decision cannot rule out a competing offer retrospectively.
    """
    from v38.engine import Graph

    out = {}
    for accepted in events:
        if accepted.act != m.ACCEPT or accepted.time is None:
            continue
        before = Graph(e for e in events if e.time is None or e.time <= accepted.time)
        if len(before.origins) < 2:
            continue
        returns = defaultdict(list)
        ended = set()
        uncertain = False
        for e in before.events:
            if e.act not in ("O_Returned", m.CANCEL, "O_Refused"):
                continue
            if e.act == "O_Returned" and (before.edge(e) or e.time == accepted.time):
                uncertain = True
                continue
            if before.edge(e) or e.time >= accepted.time:
                continue
            if e.act == "O_Returned":
                returns[e.owner].append(e.pos)
            else:
                ended.add(e.owner)
        alternatives = set(returns) - ended
        verified = (
            not uncertain
            and not before.edge(accepted)
            and alternatives == {accepted.owner}
            and len(returns[accepted.owner]) == 1
        )
        out[accepted.pos] = {
            "consistent": verified,
            "candidates": sorted(alternatives),
            "return_rows": sorted(p for rows in returns.values() for p in rows),
        }
    return out


def return_check(detail, verification):
    path = detail.get("path", [])
    return verification.get(path[1]) if len(path) == 3 else None


def weight(doc):
    return PLAN["costs"][doc[0]]


def optimize(groups):
    """Solve minimum cost union of demand alternatives, exactly, with memoization.

    groups[i] is an OR of non-empty sets of (kind, scope, target) documents.
    Retire documents no longer shared before memoizing the residual subproblem.
    """
    if not groups:
        return ()
    demands = []
    for choices in groups:
        unique = {frozenset(choice) for choice in choices}
        if not unique or not all(unique):
            raise ValueError("Empty evidence demand")
        demands.append(
            tuple(
                sorted(
                    (x for x in unique if not any(y < x for y in unique)),
                    key=lambda x: sorted(x),
                )
            )
        )
    # Factor independent documents. Avoid exponential combinations of unrelated calls.
    fixed = set()
    pending = []
    for ops in demands:
        if len(ops) == 1:
            fixed.update(ops[0])
        else:
            pending.append(ops)
    future = [frozenset() for _ in range(len(pending) + 1)]
    for i in range(len(pending) - 1, -1, -1):
        future[i] = future[i + 1].union(*pending[i])

    def order(items):
        return (sum(weight(doc) for doc in items), len(items), sorted(items))

    # Only documents that can still be reused distinguish two partial plans.
    states = {frozenset(fixed) & future[0]: frozenset(fixed)}
    for i, options_for_step in enumerate(pending):
        following = {}
        for paid, chosen in states.items():
            for option in options_for_step:
                state = (paid | option) & future[i + 1]
                candidate = chosen | option
                if state not in following or order(candidate) < order(following[state]):
                    following[state] = candidate
        states = following
    return tuple(sorted(states[frozenset()]))


def options(code, detail):
    row = detail.get("anchor")
    row = str(row) if row is not None else code
    owner = detail.get("owner")
    scope = ("offer", owner) if owner else ("row", row)

    def document(kind):
        if kind == "log_coverage":
            return kind, "application", "timeline"
        if kind in ("offer_file", "link_register", "attributes"):
            return (kind, *scope)
        return kind, "row", row

    needed = set()
    call = None
    if detail.get("structural_warning"):
        needed.add(document("link_register"))
    for request in detail.get("requests", []):
        if request in ("contact", "contact_content"):
            call = request
        elif request == "verify_record_coverage":
            needed.add(document("log_coverage"))
        elif (
            request
            in {
                "locate_creation",
                "verify_identity",
                "resolve_identity",
                "resolve_creation",
                "identity",
                "creation",
                "resolve_conflict",
            }
            or "link" in request
            or "offer_id" in request
        ):
            needed.add(document("link_register"))
        elif request in (
            "attribute",
            "obtain_terms",
            "check_signed_terms",
        ) or request.startswith(
            ("obtain_", "verify_Credit", "verify_Offered", "verify_Selected")
        ):
            needed.add(document("offer_file" if owner else "attributes"))
        elif request in (
            "verify_time",
            "resolve_time",
            "verify_order",
            "review_sequence",
            "chronology",
            "verify_adjacency",
        ):
            needed.add(document("chronology"))
        else:
            needed.add(document("event_audit"))
    if detail.get("absence_dependent"):
        needed.add(document("log_coverage"))
    if call:
        tasks = {document("call_content")}
        if call == "contact":
            tasks.add(document("call_record"))
        return [tasks | needed, {document("transcript")} | needed]
    if not needed and detail["supported"] in ("UNKNOWN", "CONFLICT", "VIOLATION"):
        needed.add(document("offer_file" if owner else "manual"))
    return [needed] if needed else []


def plan(panel):
    groups = []
    tasks = []
    baseline = 0
    for code, r in panel.items():
        for d in r["anchors"]:
            opts = options(code, d)
            if not opts:
                continue
            groups.append(opts)
            baseline += min(sum(weight(t) for t in opt) for opt in opts)
            tasks.append(
                {
                    "rule": code,
                    "anchor": d["anchor"],
                    "status": d["supported"],
                    "why": d["reason"],
                    "alternatives": [sorted(opt) for opt in opts],
                }
            )
    chosen = optimize(groups)
    for task, group in zip(tasks, groups, strict=True):
        task["selected"] = sorted(next(o for o in group if o.issubset(chosen)))
    return {
        "documents": chosen,
        "demands": tasks,
        "independent_cost": baseline,
        "joint_cost": sum(map(weight, chosen)),
        "unit": "assumed document retrieval cost",
    }
