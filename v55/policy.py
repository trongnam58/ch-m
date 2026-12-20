"""Evidence gate for v5.5. Workers see one observable log and scoped attestations only."""

from v5.graph import ACCEPT, CREATE, LINKABLE, ONLINE, SENT, Graph, check_link, key
from v5.reconciliation import reconcile
from v5.symbolic import close_in_time, evaluate, proof, uncertain
from v52.controls import NO, UNK, YES, visible
from v53 import policy as prior
from v54.routing import clues

CERTIFIABLE = frozenset({"R02", "R03", "R04", "R06", "R10", "R11", "R22"})
BRIDGED = {"R03", "R06", "R14", "R17", "R19"}
DISPATCH = {"R05", "R07", "R09", "R15", "R16"}
APP = "A_Create Application"
AMOUNT = "case:RequestedAmount"
CONFLICT = "CONFLICT"


def valid_dispatch(g, e):
    return bool(
        e
        and e.act in (SENT, ONLINE)
        and not g.issue(e, True)
        and not check_link(g, e, e.owner, confirm=True)
    )


def call_floor(g, anchor):
    """An application and an earlier offer are mandatory. Honor any known sends."""
    roots = g.members(APP)
    if len(roots) != 1 or g.issue(roots[0]) or g.issue(anchor):
        return None
    offers = [
        o
        for o in g.members(CREATE)
        if not g.issue(o) and roots[0].time < o.time < anchor.time
    ]
    if not offers:
        return None
    sent = [e for e in g.events if e.act in (SENT, ONLINE)]
    if sent:
        owners = {o.eid for o in offers}
        dates = [
            e.time
            for e in sent
            if valid_dispatch(g, e) and e.owner in owners and e.time < anchor.time
        ]
        return min(dates, default=None)
    return min(o.time for o in offers)


def _path(g, rule, a):
    if g.issue(a):
        return uncertain(g, rule, a, g.issue(a))
    call = rule.key == "R12"
    floor = call_floor(g, a) if call else None
    if call and floor is None:
        return uncertain(g, rule, a, "missing_call_context")
    suspect = []
    for b in g.members(rule.a):
        if call and b.life in {"schedule", "start", "resume", "suspend", "ate_abort"}:
            continue
        if b.time is not None and b.time > a.time:
            continue
        if g.issue(b) or b.time == a.time:
            suspect.append(b)
            continue
        if not close_in_time(b, a, rule):
            continue
        if (call and b.time <= floor) or (not call and not valid_dispatch(g, b)):
            suspect.append(b)
            continue
        if call:
            offer = min(
                (
                    o
                    for o in g.members(CREATE)
                    if not g.issue(o) and g.members(APP)[0].time < o.time <= floor
                ),
                key=lambda x: x.time,
            )
            send = next(
                (
                    s
                    for s in g.events
                    if s.time == floor
                    and valid_dispatch(g, s)
                    and g.origin(s.owner).time > g.members(APP)[0].time
                ),
                None,
            )
            origin = g.origin(send.owner) if send else offer
            return proof(
                g, rule, a, YES, "bounded_call", b, g.members(APP)[0], origin, send
            )
        return proof(
            g, rule, a, YES, "verified_dispatch", b, g.origin(b.owner), owner=b.owner
        )
    if suspect:
        return uncertain(
            g,
            rule,
            a,
            "conflict_call_context" if call else "invalid_dispatch",
            *suspect,
        )
    return proof(g, rule, a, NO, "no_recorded_witness")


def _check_links(g, links, blocked):
    changes = []
    for eid, owner in sorted(links.items()):
        event = g.one(eid)
        if (
            not event
            or event.act != ACCEPT
            or event.owner != owner
            or not owner
            or owner in blocked
            or check_link(g, event, owner, confirm=True)
        ):
            raise ValueError("Unusable acceptance link")
        digest = key(g.revision, eid, owner)
        changes.append(
            {
                "field": "OfferID",
                "event": eid,
                "issuer": "link_register",
                "document": digest,
                "fact_sha256": digest,
            }
        )
    return (
        g._make(g.case, g.source, g.revision, g.events, tuple(changes))
        if changes
        else g
    )


def _multiple(g, event):
    return (
        sum(
            o.time is None or event.time is None or o.time <= event.time
            for o in g.members(CREATE)
        )
        > 1
    )


def _certifies(g, code, anchors, blocked):
    # Completeness establishes absence only within its own view and rule.
    if not anchors or any(
        g.issue(e) for e in g.events if e.act in {g.rules[code].a, g.rules[code].b}
    ):
        return False
    if code in {"R03", "R04", "R06", "R11", "R22"}:
        if any(
            g.issue(e, True)
            or e.owner in blocked
            or check_link(g, e, e.owner, confirm=True)
            for e in g.events
            if e.act in LINKABLE
        ):
            return False
        if any(g.issue(o) for o in g.members(CREATE)):
            return False
    if code == "R06":
        for a in anchors:
            if a["reason"] != "verify_refusal_coverage":
                return False
            matches = [e for e in g.members(ACCEPT) if e.uid in a["citations"]]
            if len(matches) != 1 or (
                _multiple(g, matches[0])
                and not any(change["event"] == matches[0].eid for change in g.changes)
            ):
                return False
    return all(
        not a.get("quarantined")
        and not a["requires_link_check"]
        and a["observed"] != CONFLICT
        and (a["status"] == YES or code == "R06")
        for a in anchors
    )


def _replace(panel, code, anchors):
    item = panel[code]
    item["anchors"] = anchors
    item["status"] = prior.summary(a["status"] for a in anchors)
    item["observed"] = prior.summary(a["observed"] for a in anchors)


def _prepare(g, panel):
    for code in ("R12", "R15"):
        rule = g.rules[code]
        _replace(panel, code, [_path(g, rule, a) for a in g.members(rule.b)])
    amounts = [e for e in g.events if e.values.get(AMOUNT) is not None]
    if amounts and any(
        type(e.values[AMOUNT]) not in (int, float)
        or e.values[AMOUNT] != amounts[0].values[AMOUNT]
        for e in amounts
    ):
        _replace(
            panel,
            "R20",
            [
                uncertain(
                    g, g.rules["R20"], amounts[0], "conflict_case_amount", *amounts[1:]
                )
            ],
        )
    for d in panel["R17"]["anchors"]:
        owner = g.origin(d["owner"])
        if not owner or d["observed"] == CONFLICT:
            continue
        x = owner.values.get("CreditScore")
        if type(x) in (int, float) and x <= 0:
            d["observed"] = CONFLICT if x < 0 else UNK
            d["reason"] = "conflict_score" if x < 0 else "zero_score_unconfirmed"
            d["proof_sha256"] = key(d["proof_sha256"], d["reason"])
            d["requests"] = sorted(set(d["requests"]) | {"offer_file"})
    _replace(panel, "R17", panel["R17"]["anchors"])


def _pending(g, panel, decisions, details, blocked, certified):
    events = {e.uid: e for e in g.events}
    digest = key(details)
    pending = {}
    for k, state in decisions.items():
        if state not in (UNK, CONFLICT):
            continue
        tasks = {}
        anchors = panel[k]["anchors"]

        def add(
            source, e, target, action, context=(), *, k=k, state=state, tasks=tasks
        ):
            task = {
                "source": source,
                "target": target,
                "anchor": e.pos + 1 if e else None,
                "event": e.uid if e else None,
                "activity": e.act if e else None,
                "window_days": g.rules[k].days,
                "context": list(context),
                "action": action,
                "state": state,
            }
            tasks[source, task["event"], target] = task

        if k in CERTIFIABLE and k not in certified and anchors:
            first = events.get(anchors[0]["anchor"])
            if first:
                add("coverage", first, "case_scope_" + k, "certify")
        for a in anchors:
            ev = events.get(a["anchor"])
            if k in BRIDGED and (a["requires_link_check"] or k == "R06"):
                for link in g.members(ACCEPT):
                    if (
                        link.uid in a["citations"]
                        and not g.issue(link, True)
                        and (a["requires_link_check"] or _multiple(g, link))
                    ):
                        add("link_register", link, "link_" + link.uid, "verify")
            if k == "R17" and a["reason"] in (
                "zero_score_unconfirmed",
                "conflict_score",
            ):
                add(
                    "credit_register",
                    g.origin(a["owner"]),
                    "score_" + key(a["owner"]),
                    "reconcile",
                )
            if k == "R20" and ev and state == UNK and ev.act == APP:
                add(
                    "application",
                    ev,
                    "application",
                    "reconcile",
                    clues(g, k, ev, blocked),
                )
            if (
                k in DISPATCH | {"R12"}
                and a["reason"] == "no_recorded_witness"
                and ev
                and state == UNK
            ):
                source = "call_log" if k == "R12" else "dispatch"
                owners = (
                    [x.eid for x in g.members(CREATE)] if k == "R15" else [ev.owner]
                )
                reconcile_only = source == "dispatch" and (
                    not owners
                    or all(
                        not g.origin(o)
                        or any(x.act in (SENT, ONLINE) for x in g.offers[o])
                        for o in owners
                    )
                )
                target = (
                    "application"
                    if k in ("R12", "R15")
                    else "offer_" + key(g.case, ev.owner)
                    if ev.owner
                    else "unbound_" + ev.uid
                )
                add(
                    source,
                    ev,
                    target,
                    "reconcile" if reconcile_only else "supplement",
                    clues(g, k, ev, blocked),
                )
            if a["observed"] == CONFLICT or a["reason"] in (
                "invalid_dispatch",
                "missing_call_context",
            ):
                add("review_" + k, ev, "check_" + key(k, a["anchor"]), "reconcile")
        if not tasks:
            e = events.get(details[k].get("gap_event")) or (
                events.get(anchors[0]["anchor"]) if anchors else None
            )
            add("review_" + k, e, "check_" + key(k, e.uid if e else None), "review")
        tasks = list(tasks.values())
        flagged = panel[k]["status"] == NO
        pending[k] = {
            "rule": k,
            "state": state,
            "proof_digest": digest,
            "tasks": tasks,
            "reasons": details[k]["reasons"],
            "trace_flag": flagged,
            "tier": 0
            if state == CONFLICT
            else 1
            if any(t["context"] for t in tasks)
            else 2,
        }
    return pending


def assess(rows, *, certified=(), links=None, queue=True):
    certified = frozenset(certified)
    if not certified <= CERTIFIABLE:
        raise ValueError("Unsupported completeness scope")
    if not rows:
        if certified or links:
            raise ValueError("No evidence for empty case")
        return prior.assess([]) | {"pending": {}}
    g = Graph.build(visible(rows), key("blind-view"))
    blocked, _ = reconcile(g, None)
    g = _check_links(g, links or {}, blocked)
    # Simultaneous nonpositive offered principal and cost cannot be interpreted
    # as two independent findings on a usable loan. Reconcile the record first.
    joint = {
        ("field", o.uid, f)
        for o in g.members(CREATE)
        if all(
            type(o.values.get(n)) in (int, float) and o.values[n] <= 0
            for n in ("OfferedAmount", "MonthlyCost")
        )
        for f in ("OfferedAmount", "MonthlyCost")
    }
    blocked = blocked | joint
    panel = evaluate(g, blocked=blocked)
    _prepare(g, panel)
    decisions, details, _review = prior.decide(g, panel, blocked)
    for code in sorted(certified):
        if decisions[code] == UNK and _certifies(
            g, code, panel[code]["anchors"], blocked
        ):
            decisions[code] = YES
            details[code].update(
                scope="certified_case_scope",
                reasons=[],
                completeness=key(g.revision, code),
            )
    pending = (
        _pending(g, panel, decisions, details, blocked, certified) if queue else {}
    )
    return {
        "decisions": decisions,
        "details": details,
        "pending": pending,
        "legal_verdict": None,
        "case_flags": [],
        "event_index": {
            e.uid: {"activity": e.act, "visible_row": e.pos + 1} for e in g.events
        }
        if queue
        else {},
    }
