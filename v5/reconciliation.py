"""Check the union of recorded and independent assertions, without feeding it to ranking."""

from collections import defaultdict
from dataclasses import replace
from types import MappingProxyType

from .evidence import FIELDS, LINK, missing
from .feedback import bind_fact, normalize_fact
from .graph import ACCEPT, LINKABLE, PENDING, TERMINAL, check_link


def reconcile(g, register):
    """Build a private validation view. No projected link becomes evidence here."""
    projected = []
    groups = defaultdict(list)
    issues = defaultdict(set)
    fields = set()
    disputed_links = set()
    linked_owners = set()
    if register:
        if register.source != g.source:
            raise ValueError("Wrong independent register")
        for (case, eid, field), f in register.facts.items():
            if case != g.case:
                continue
            event = g.one(eid)
            if not event:
                if field == LINK:
                    groups[f["value"]].append(f)
                    issues[f["value"]].add("missing_or_duplicate_event")
                else:
                    issues[eid].add("missing_or_duplicate_event")
                    groups[eid].append(f)
                continue
            if field == LINK and event.act not in LINKABLE:
                raise ValueError("Register link outside activity scope")
            if field != LINK and field not in FIELDS.get(event.act, ()):
                raise ValueError("Register attribute outside activity scope")
            owner = f["value"] if field == LINK else event.owner or eid
            if field == LINK:
                linked_owners.add(owner)
            groups[owner].append(f)
            if not missing(event, field):
                recorded = event.owner if field == LINK else event.values[field]
                try:
                    current = normalize_fact(dict(f, value=recorded))
                except ValueError:
                    current = None
                if current != dict(f):
                    issues[owner].add("contradictory_recorded_value")
                    if field == LINK:
                        disputed_links.update((owner, event.owner))
                        issues[event.owner].add("contradictory_recorded_value")
                        groups[event.owner].append(f)
                    else:
                        fields.add(("field", event.uid, field))
    for e in g.events:
        f = register.match(g, e.eid, LINK) if register and e.act in LINKABLE else None
        if f and not e.owner and g.one(e.eid) is e:
            e = replace(e, values=MappingProxyType(dict(e.values, OfferID=f["value"])))
        projected.append(e)
    view = g._make(g.case, g.source, g.revision, projected, g.changes)
    for owner, events in view.offers.items():
        if not owner:
            continue
        terminals = [e for e in events if e.act in TERMINAL and e.life == "complete"]
        if len(terminals) > 1:
            issues[owner].add("terminal_conflict")
        for e in events:
            if e.act not in LINKABLE:
                continue
            problem = check_link(view, e, owner, confirm=True)
            if problem and (
                owner in linked_owners
                or problem
                in {
                    "terminal_conflict",
                    "event_after_terminal",
                    "inconsistent_order",
                    "duplicate_stage",
                    "inconsistent_offer",
                    "conflict_identity",
                }
            ):
                issues[owner].add(problem)
    # Even different offers may compete for the same pending decision.
    for p in view.members(PENDING):
        if p.time is None:
            continue
        earlier = [
            e
            for e in view.members(ACCEPT)
            if e.life == "complete"
            and e.owner
            and e.time is not None
            and e.time < p.time
        ]
        if len(earlier) > 1 or (p.owner and any(x.owner != p.owner for x in earlier)):
            for e in earlier:
                if e.owner in linked_owners:
                    issues[e.owner].add("ambiguous_pending_owner")
    blocked = set(fields)
    ledger = []
    for owner, reasons in sorted(issues.items()):
        if not reasons:
            continue
        facts = groups[owner]
        linked = list(view.offers.get(owner, ()))
        ids = {e.uid for e in linked} | {
            e.uid for f in facts for e in g.ids.get(f["event"], ())
        }
        # Attribute conflicts only affect the guard using that field.
        if reasons != {"contradictory_recorded_value"} or owner in disputed_links:
            blocked.add(owner)
            blocked.update(
                ("event", e.uid) for e in g.events if e.uid in ids and e.act in LINKABLE
            )
        ledger.append(
            {
                "owner": owner,
                "reason": ", ".join(sorted(reasons)),
                "events": sorted(ids),
                "documents": sorted({x["document"] for x in facts}),
                "issuer": register.issuer if register and facts else None,
                "facts": [
                    dict(f, fact_sha256=bind_fact(g.source, register.issuer, f))
                    for f in sorted(facts, key=lambda x: (x["event"], x["field"]))
                ],
                "recorded": [
                    {
                        "uid": e.uid,
                        "event": e.eid,
                        "owner": e.owner,
                        "values": {
                            f["field"]: e.values.get(f["field"])
                            for f in facts
                            if f["event"] == e.eid
                        },
                    }
                    for e in g.events
                    if e.uid in ids
                ],
            }
        )
    return frozenset(blocked), ledger
