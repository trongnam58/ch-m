"""Evaluate all 22 technical controls on one graph. Never infer a legal verdict."""

from .graph import ACCEPT, CANCEL, CHANNELS, CREATE, DAY, REFUSE, TERMINAL, key

YES, NO, UNKNOWN, CONFLICT, OFF = (
    "SATISFIED",
    "VIOLATION",
    "UNKNOWN",
    "CONFLICT",
    "INACTIVE",
)
from .graph import INCOMPLETE, LINKABLE, check_link

DIRECT = {"R04", "R05", "R07", "R09", "R16", "R18"}
BRIDGE = {"R14", "R17", "R19"}
CONFIRM = {"R03", "R06", "R11", "R22"}


def guard(e, r):
    field, op, target = r.guard
    x = e.values.get(field)
    if op == ">":
        return x > target if type(x) in (int, float) else None
    return x == target if type(x) is type(target) else None


def summary(states):
    states = set(states)
    return next((s for s in (CONFLICT, NO, UNKNOWN, YES) if s in states), OFF)


RELATIONAL = DIRECT | BRIDGE | CONFIRM


def requirements(r, why, observed, unresolved):
    """Independent obligations may coexist. Never parse substrings of reason codes."""
    needs = set()
    if unresolved or why in {
        "missing_link",
        "missing_origin",
        "unclear_acceptance",
        "verify_terminal_link",
        "missing_identity",
    }:
        needs.add("link_register")
    if why in {
        "ambiguous_time",
        "verify_adjacency",
        "missing_time",
        "adjacent_acceptance",
    }:
        needs.add("chronology")
    if why == "verify_refusal_coverage":
        needs.add("refusal_coverage")
    if why == "missing_completion":
        needs.add("lifecycle")
    if r.guard and why in {"failed_" + r.guard[0], "missing_" + r.guard[0]}:
        needs.add("offer_file")
    if r.key == "R12":
        needs.add("contact")
    if observed == CONFLICT:
        needs.add("conflict")
    if observed == NO and not r.guard:
        needs.add("event_audit")
    if (
        observed == YES
        and r.key != "R20"
        or why
        in {
            "no_recorded_witness",
            "verify_open_offer",
            "verify_adjacency",
            "adjacent_acceptance",
        }
        or r.key == "R04"
    ):
        needs.add("log_coverage")
    if not needs and observed == UNKNOWN:
        needs.add("event_audit")
    return sorted(needs)


def proof(
    g, r, anchor, state, why, *others, owner=None, explicit=False, unresolved=False
):
    path = list(dict.fromkeys(e for e in (anchor, *others) if e is not None))
    obs = state
    if state in (YES, NO) and (
        unresolved
        or r.key in ("R03", "R04")
        or (state == YES and r.template.startswith("Not "))
        or (state == NO and not explicit)
    ):
        obs = UNKNOWN
    # Only bind mutable fields on the actual evidence path. The event UID
    # commits to the immutable source record, including time and lifecycle.
    deps = []
    for event in path:
        if r.key in RELATIONAL and event.act in LINKABLE:
            deps.append((event, "OfferID"))
        if (
            r.guard
            and event.act == r.a
            and (
                (r.key == "R13" and identity_issue(g, event) is None)
                or why
                in {
                    "failed_" + r.guard[0],
                    "missing_" + r.guard[0],
                    "accepted_offer",
                    "same_offer",
                    "positive_cost",
                    "positive_request",
                    "recorded_pair",
                }
                or (r.key == "R20" and why == "no_recorded_witness")
            )
        ):
            deps.append((event, r.guard[0]))
    dependencies = [{"uid": e.uid, "field": field} for e, field in deps]
    sources = [
        {
            "uid": e.uid,
            "field": field,
            "document": d["document"],
            "issuer": d["issuer"],
            "fact_sha256": d["fact_sha256"],
        }
        for e, field in deps
        for d in g.changes
        if d["event"] == e.eid and d["field"] == field
    ]
    docs = sorted({s["document"] for s in sources})
    uids = [e.uid for e in path]
    return {
        "anchor": anchor.uid if anchor else None,
        "owner": owner,
        "status": state,
        "observed": obs,
        "reason": why,
        "citations": uids,
        "documents": docs,
        "dependencies": dependencies,
        "sources": sources,
        "requests": requirements(r, why, obs, unresolved),
        "requires_link_check": unresolved,
        "proof_sha256": key(
            g.revision, r.key, state, obs, why, uids, dependencies, sources
        ),
    }


def uncertain(g, r, a, why, *path, owner=None):
    state = CONFLICT if why.startswith("conflict") else UNKNOWN
    return proof(g, r, a, state, why, *path, owner=owner)


def close_in_time(first, last, rule):
    return first.time < last.time and (
        rule.days is None or last.time - first.time <= rule.days * DAY
    )


def adjacency(g, first, last):
    if any(
        e.time is None or (e not in (first, last) and e.time in (first.time, last.time))
        for e in g.events
    ):
        return None
    return not any(first.time < e.time < last.time for e in g.events)


def direct(g, r, a, targets, reverse):
    """A witness must be reachable through a unique creation edge on this offer."""
    owner = a.owner
    # A contradictory source identifier taints all paths on the same owner,
    # including paths that happen not to visit the conflicting event.
    conflicts = [e for e in g.offers.get(owner, ()) if e.eid and len(g.ids[e.eid]) > 1]
    if conflicts:
        return uncertain(g, r, a, "conflict_identity", *conflicts, owner=owner)
    problem = g.issue(a, True)
    if problem:
        return uncertain(g, r, a, problem, owner=owner)
    uncertain_targets = []
    for b in targets:
        if b.owner != owner and any(
            e.act == "O_Create Offer" for e in g.ids.get(b.owner, ())
        ):
            continue
        left, right = (b, a) if reverse else (a, b)
        if b.time is not None and not close_in_time(left, right, r):
            if left.time == right.time:
                uncertain_targets.append(("ambiguous_time", b))
            elif left.time > right.time and r.key in ("R04", "R18"):
                uncertain_targets.append(("conflict_time", b))
            continue
        problem = g.issue(b, True)
        if problem:
            uncertain_targets.append((problem, b))
            continue
        if r.key == "R04":
            near = adjacency(g, b, a)
            if near is None:
                uncertain_targets.append(("ambiguous_time", b))
            if not near:
                continue
        if r.guard:
            ok = guard(b, r)
            if ok is None:
                return uncertain(g, r, a, "missing_" + r.guard[0], b, owner=owner)
            if not ok:
                return proof(
                    g,
                    r,
                    a,
                    NO,
                    "failed_" + r.guard[0],
                    b,
                    owner=owner,
                    explicit=True,
                    unresolved=g.warning(owner),
                )
        return proof(
            g,
            r,
            a,
            YES,
            "same_offer",
            b,
            g.origin(owner),
            owner=owner,
            unresolved=g.warning(owner),
        )
    if uncertain_targets:
        issue, b = max(uncertain_targets, key=lambda p: p[0].startswith("conflict"))
        return uncertain(g, r, a, issue, b, owner=owner)
    return proof(g, r, a, NO, "no_recorded_witness", g.origin(owner), owner=owner)


def accepted(g, r, p, expected=None):
    """Bind pending to one earlier completed acceptance and to its exact source."""
    problem = g.issue(p)
    anchor = expected or p
    if problem:
        return uncertain(g, r, anchor, problem, p)
    prefix = [e for e in g.events if e.time is None or e.time <= p.time]
    matches = [e for e in prefix if e.act == ACCEPT and e.life == "complete"]
    if (
        len(matches) != 1
        or (expected and matches[0] != expected)
        or any(
            e.act == ACCEPT and e.life not in INCOMPLETE and e.life != "complete"
            for e in prefix
        )
    ):
        return uncertain(g, r, anchor, "unclear_acceptance", p, *matches)
    a = matches[0]
    owner = a.owner
    c = g.origin(owner)
    issue = g.issue(a, True)
    if issue or a.time == p.time or (p.owner and p.owner != owner):
        return uncertain(
            g,
            r,
            anchor,
            issue
            or ("conflict_owner" if p.owner and p.owner != owner else "ambiguous_time"),
            p,
            a,
            c,
            owner=owner,
        )
    multiple = (
        sum(e.act == CREATE and (e.time is None or e.time <= a.time) for e in prefix)
        > 1
    )
    linked = any(x["event"] == a.eid and x["field"] == "OfferID" for x in g.changes)
    uncertain_owner = (multiple and not linked) or bool(
        check_link(g, a, owner, confirm=True)
    )
    if r.key == "R03":
        return proof(
            g,
            r,
            a,
            YES,
            "adjacent_acceptance",
            p,
            c,
            owner=owner,
            unresolved=uncertain_owner,
        )
    if r.key == "R06":
        issues = []
        refusals = []
        for b in prefix:
            if b.act != REFUSE:
                continue
            problem = g.issue(b, True)
            if problem or b.time == p.time:
                issues.append((problem or "ambiguous_time", b))
            elif b.owner == owner:
                refusals.append(b)
        if refusals:
            return uncertain(
                g,
                r,
                p,
                "conflict_refusal",
                a,
                c,
                *refusals,
                *(b for _, b in issues),
                owner=owner,
            )
        if issues:
            reason = max(
                (i for i, _ in issues), key=lambda x: (x.startswith("conflict"), x)
            )
            return uncertain(
                g, r, p, reason, a, c, *(b for _, b in issues), owner=owner
            )
        return uncertain(g, r, p, "verify_refusal_coverage", a, c, owner=owner)
    ok = guard(c, r)
    if ok is None:
        return proof(
            g,
            r,
            p,
            UNKNOWN,
            "missing_" + r.guard[0],
            a,
            c,
            owner=owner,
            unresolved=uncertain_owner,
        )
    return proof(
        g,
        r,
        p,
        YES if ok else NO,
        "accepted_offer" if ok else "failed_" + r.guard[0],
        a,
        c,
        owner=owner,
        explicit=True,
        unresolved=uncertain_owner,
    )


def cancellations(g, r, a, blocked):
    ends = [e for e in g.events if e.act in TERMINAL]
    for c in g.members(CREATE):
        if c.time is not None and a.time is not None and c.time > a.time:
            continue
        problem = g.issue(a) or g.issue(c)
        if problem or a.time == c.time:
            yield uncertain(g, r, a, problem or "ambiguous_time", c, owner=c.eid)
            continue
        related = [e for e in ends if e.owner == c.eid]
        closed = [e for e in related if not g.issue(e, True) and e.time < a.time]
        if closed:
            if c.eid in blocked or any(("event", e.uid) in blocked for e in closed):
                yield proof(g, r, a, OFF, "disputed_closure", c, *closed, owner=c.eid)
            continue
        uncertain_end = any(
            (e.time is None or e.time <= a.time) and not g.origin(e.owner) for e in ends
        )
        if any((g.issue(e, True) or "").startswith("conflict") for e in related):
            yield uncertain(g, r, a, "conflict_terminal", c, *related, owner=c.eid)
            continue
        if uncertain_end or any(g.issue(e, True) or e.time == a.time for e in related):
            yield uncertain(g, r, a, "verify_terminal_link", c, *related, owner=c.eid)
            continue
        b = next(
            (e for e in related if e.act == CANCEL and close_in_time(a, e, r)), None
        )
        if b:
            yield proof(
                g,
                r,
                a,
                YES,
                "same_offer_cancelled",
                c,
                b,
                owner=c.eid,
                unresolved=g.warning(c.eid),
            )
        else:
            yield uncertain(g, r, a, "verify_open_offer", c, owner=c.eid)


def identity_issue(g, e):
    # A non-temporal predicate needs event identity but never a clock.
    if not e.eid:
        return "missing_identity"
    if g.one(e.eid) is not e:
        return "conflict_identity"
    return None if e.life == "complete" else "missing_completion"


def temporal(g, r, a, targets, reverse, blocked):
    issue = g.issue(a) if r.key == "R08" else identity_issue(g, a)
    if issue:
        return uncertain(g, r, a, issue)
    if r.guard:
        ok = guard(a, r)
        if ok is None:
            return uncertain(g, r, a, "missing_" + r.guard[0])
        if not ok:
            if ("field", a.uid, r.guard[0]) in blocked:
                return proof(g, r, a, OFF, "disputed_guard")
            return None
    neg = r.template.startswith("Not ")
    ambiguous = None
    for b in targets:
        if r.key == "R12" and b.life in {
            "schedule",
            "start",
            "resume",
            "suspend",
            "ate_abort",
        }:
            continue
        issue = g.issue(b) if r.key in ("R08", "R12") else identity_issue(g, b)
        if b.time is None or a.time is None or a.time == b.time:
            ambiguous = (issue or "ambiguous_time", b)
            continue
        if not close_in_time(*((b, a) if reverse else (a, b)), r):
            continue
        if issue:
            ambiguous = (issue, b)
            continue
        return proof(
            g,
            r,
            a,
            NO if neg else YES,
            "forbidden_pair" if neg else "recorded_pair",
            b,
            explicit=neg,
        )
    if ambiguous:
        return uncertain(g, r, a, *ambiguous)
    return proof(g, r, a, YES if neg else NO, "no_recorded_witness")


def anchors(g, r, channel, blocked):
    k = r.key
    reverse = r.template.endswith("Precedence")
    left, right = g.members(r.a, channel), g.members(r.b, channel)
    if k == "R20":
        good = next((e for e in left if not identity_issue(g, e) and guard(e, r)), None)
        if good:
            yield proof(g, r, good, YES, "positive_request")
        elif any(identity_issue(g, e) or guard(e, r) is None for e in left):
            bad = next(e for e in left if identity_issue(g, e) or guard(e, r) is None)
            yield uncertain(
                g, r, bad, identity_issue(g, bad) or "missing_" + r.guard[0]
            )
        else:
            yield proof(g, r, next(iter(left), None), NO, "no_recorded_witness")
        return
    if k == "R10":
        for a in (*left, *right):
            other = right if a in left else left
            bad = next((e for e in (*left, *right) if identity_issue(g, e)), None)
            if bad:
                yield uncertain(g, r, a, identity_issue(g, bad), bad)
            else:
                yield proof(
                    g,
                    r,
                    a,
                    NO if other else YES,
                    "forbidden_pair" if other else "no_recorded_witness",
                    *other[:1],
                    explicit=True,
                )
        return
    triggers, targets = (right, left) if reverse else (left, right)
    for a in triggers:
        if k in DIRECT:
            yield direct(g, r, a, targets, reverse)
        elif k in BRIDGE or k == "R06":
            yield accepted(g, r, a)
        elif k == "R03":
            b = next(
                (
                    e
                    for e in targets
                    if a.time is not None and e.time is not None and a.time < e.time
                ),
                None,
            )
            if not b or not adjacency(g, a, b):
                yield uncertain(g, r, a, "verify_adjacency", owner=a.owner)
            else:
                yield accepted(g, r, b, a)
        elif k in {"R11", "R22"}:
            yield from cancellations(g, r, a, blocked)
        elif k == "R21":
            ok = guard(a, r)
            if g.issue(a) or ok is None:
                yield uncertain(
                    g, r, a, g.issue(a) or "missing_MonthlyCost", owner=a.eid
                )
            else:
                yield proof(
                    g,
                    r,
                    a,
                    YES if ok else NO,
                    "positive_cost" if ok else "failed_MonthlyCost",
                    owner=a.eid,
                    explicit=True,
                )
        else:
            item = temporal(g, r, a, targets, reverse, blocked)
            if item:
                yield item


def evaluate(g, channel=CHANNELS[0], *, blocked=frozenset()):
    if channel not in CHANNELS:
        raise ValueError("Unknown channel")
    result = {}
    for k, r in g.rules.items():
        details = list(anchors(g, r, channel, blocked))
        if blocked:
            for d in details:
                if (
                    (k in RELATIONAL and d["owner"] in blocked)
                    or (
                        k in RELATIONAL
                        and any(("event", uid) in blocked for uid in d["citations"])
                    )
                    or any(
                        ("field", x["uid"], x["field"]) in blocked
                        for x in d["dependencies"]
                    )
                ):
                    d["observed"] = CONFLICT
                    d["requests"] = sorted(set(d["requests"]) | {"conflict"})
                    d["quarantined"] = True
                    d["proof_sha256"] = key(
                        d["proof_sha256"], "quarantine", d["requests"]
                    )
        raw = summary(d["status"] for d in details)
        observed = summary(d["observed"] for d in details)
        if k in CONFIRM and raw == NO:
            raise ValueError("Confirmation-only control")
        supported = UNKNOWN if observed == YES and k != "R20" else observed
        result[k] = {
            "clause": r.clause,
            "status": raw,
            "observed": observed,
            "supported": supported,
            "anchors": details,
            "proof_sha256": key(
                g.revision,
                k,
                channel,
                raw,
                observed,
                supported,
                [d["proof_sha256"] for d in details],
            ),
        }
    return result
