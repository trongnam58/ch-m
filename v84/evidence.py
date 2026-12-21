"""Enumerate alternative proofs on the full trace, then minimize the union."""

from v5.graph import CREATE, LINKABLE, check_link
from v5.symbolic import close_in_time, guard
from v52.controls import NO, YES
from v55.policy import reconcile, valid_dispatch
from v80.core import STABLE


class Limit(Exception):
    """Never publish a prefix when a resource bound was reached."""


def covers(groups, allowed, limit=4096):
    """All distinct witness unions, sorted by cardinality with stable ties.

    A larger local option can be the only common public proof across worlds.
    Only merge identical sets. There is no local shortest-path pruning.
    """
    if not groups:
        return ()
    frontier = {frozenset()}
    for group in groups:
        choices = {frozenset(path) for path in group if path and set(path) <= allowed}
        if not choices:
            return ()
        if len(choices) * len(frontier) > limit * 16:
            raise Limit
        extended = set()
        for before in frontier:
            for path in choices:
                extended.add(before | path)
                if len(extended) > limit:
                    raise Limit
        frontier = extended
    return tuple(
        sorted((tuple(sorted(x)) for x in frontier), key=lambda x: (len(x), x))
    )


def _violations(g, rule):
    """One explicit counterexample suffices. Never use a missing event as proof."""
    if rule.key == "R21":
        blocked, _ = reconcile(g, None)
        for e in g.members(CREATE):
            amount = e.values.get("OfferedAmount")
            if (
                not g.issue(e)
                and guard(e, rule) is False
                and ("field", e.uid, "MonthlyCost") not in blocked
                and not (type(amount) in (int, float) and amount <= 0)
            ):
                yield (e.eid,)
        return
    for a in g.members(rule.a):
        for b in g.members(rule.b):
            if g.issue(a) or g.issue(b):
                continue
            if rule.key == "R10" or (rule.key == "R02" and a.time < b.time):
                yield (a.eid, b.eid)
            if (
                rule.key == "R18"
                and a.time < b.time
                and b.owner == a.eid
                and guard(a, rule) is False
                and valid_dispatch(g, b)
            ):
                yield (a.eid, b.eid)


def _positive(g, r, anchor, targets):
    reverse = r.template.endswith("Precedence")
    for event in targets:
        if g.issue(event) or g.issue(anchor):
            continue
        a, b = (event, anchor) if reverse else (anchor, event)
        if not close_in_time(a, b, r):
            continue
        if r.key in ("R01", "R08", "R13"):
            yield (anchor.eid, event.eid)
            continue
        if not a.owner or a.owner != b.owner:
            continue
        origin = g.origin(a.owner)
        if not origin or g.issue(origin):
            continue
        if any(
            e.act in LINKABLE and check_link(g, e, a.owner, confirm=True)
            for e in (a, b)
        ):
            continue
        yield tuple(dict.fromkeys((anchor.eid, event.eid, origin.eid)))


def paths(case, code):
    """Preserve the v8.3 decision and all recorded trigger obligations."""
    state = case.record["decisions"][code]
    if state not in STABLE:
        return ()
    g = case.graph
    r = g.rules[code]
    if state == NO and code in ("R02", "R10", "R18", "R21"):
        alternatives = tuple(_violations(g, r))
        return (alternatives,) if alternatives else ()
    if state != YES or code not in ("R01", "R05", "R07", "R08", "R09", "R13", "R16"):
        return case.paths(code)
    reverse = r.template.endswith("Precedence")
    anchors = g.members(r.b if reverse else r.a)
    targets = g.members(r.a if reverse else r.b)
    if r.guard:
        anchors = [a for a in anchors if guard(a, r) is True]
    return tuple(tuple(_positive(g, r, a, targets)) for a in anchors)
