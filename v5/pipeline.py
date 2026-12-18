"""Trace, propose, verify, update a private revision, and reason again."""

from . import VERSION
from .evidence import (
    FIELDS,
    LINK,
    apply,
    binding,
    can_confirm,
    check_link,
    missing,
    plan,
)
from .feedback import validate_reply
from .graph import CHANNELS, LINKABLE, STAGES
from .neural import WEIGHTS, assess
from .neural import rank as neural_rank
from .probes import diagnostics
from .reconciliation import reconcile
from .symbolic import evaluate


class DirectLookup:
    """Exact key access when an external event register is available."""

    def __init__(self, register):
        if register is None:
            raise ValueError("Direct lookup requires a pinned register")
        self.register = register

    def __call__(self, g, event):
        match = self.register.match(g, event.eid, LINK)
        return [match["value"]] if match else []


def suggest(g, rank, register, blocked):
    for e in g.events:
        if (
            e.act not in (LINKABLE if isinstance(rank, DirectLookup) else STAGES)
            or e.owner
            or rank is None
        ):
            continue
        result = assess(g, e) if rank is neural_rank else None
        for owner in result.selected if result else rank(g, e)[:2]:
            issue = check_link(g, e, owner)
            fact = register.match(g, e.eid, LINK) if register else None
            state = issue or (
                "no_independent_evidence"
                if not fact
                else "verified"
                if fact["value"] == owner
                else "register_disagrees"
            )
            if owner in blocked or ("event", e.uid) in blocked:
                state = "quarantined"
            yield {
                "event": e.eid,
                "uid": e.uid,
                "offer": owner,
                "check": state,
                "origin": result.issued_by
                if result
                else "direct"
                if isinstance(rank, DirectLookup)
                else "custom",
            }


def changes(before, after):
    def scope(row):
        return {k: row[k] for k in ("status", "observed", "supported")}

    return {
        k: {"before": scope(v), "after": scope(after[k])}
        for k, v in before.items()
        if scope(v) != scope(after[k])
    }


def run(graph, *, channel=CHANNELS[0], rank=neural_rank, register=None, feedback=()):
    blocked, conflicts = reconcile(graph, register)
    g = graph
    history = []
    panel = evaluate(g, channel, blocked=blocked)
    pending = list(reversed(feedback))
    holds = []
    if register and any(
        isinstance(x, dict) and "issuer" in x and x["issuer"] != register.issuer
        for x in pending
    ):
        # Nothing from this submission is applied under another authority.
        holds.append("issuer_mismatch")
    while True:
        proposals = list(suggest(g, rank, register, blocked))
        if "issuer_mismatch" in holds:
            break
        approved = next((x for x in proposals if x["check"] == "verified"), None)
        # A human can provide a fact outside top-k. Never use a model score as proof.
        if (
            pending
            and isinstance(pending[-1], dict)
            and pending[-1].get("revision") == g.revision
        ):
            reply = pending.pop()
            automatic = False
        elif approved:
            reply = dict(
                register.match(g, approved["event"], LINK),
                revision=g.revision,
                reviewer="auto",
            )
            automatic = True
        elif pending:
            raise ValueError("Stale or malformed feedback")
        else:
            break
        # Each update consumes an empty field or an unverified acceptance exactly once.
        if not automatic and register:
            e = (
                g.one(reply.get("event"))
                if isinstance(reply.get("event"), str)
                else None
            )
            if e and reply.get("field") == LINK:
                f = register.match(g, e.eid, LINK)
                if f and (
                    ("event", e.uid) in blocked
                    or e.owner in blocked
                    or f["value"] in blocked
                ):
                    validate_reply(reply, g.source, register.issuer, f)
                    if e.owner and e.owner != f["value"]:
                        raise ValueError("Cannot overwrite a recorded link")
                    holds.append("quarantined_link:" + e.eid)
                    continue
        new = apply(g, reply, register, automatic=automatic)
        following = evaluate(new, channel, blocked=blocked)
        history.append(
            dict(
                new.changes[-1],
                next_revision=new.revision,
                changes=changes(panel, following),
                suggestions=proposals,
            )
        )
        g, panel = new, following
    outstanding = []
    for e in g.events:
        if g.issue(e) or ("event", e.uid) in blocked or e.owner in blocked:
            continue
        if can_confirm(g, e):
            outstanding.append(
                {"event": e.eid, "field": LINK, "uid": e.uid, "confirm": True}
            )
        for field in (LINK,) if e.act in LINKABLE else FIELDS.get(e.act, ()):
            if missing(e, field) and ("field", e.uid, field) not in blocked:
                outstanding.append({"event": e.eid, "field": field, "uid": e.uid})
    for item in outstanding:
        f = register.match(g, item["event"], item["field"]) if register else None
        item["binding"] = binding(register, f)
    return {
        "version": VERSION,
        "conflicts": conflicts,
        "pending_review": holds,
        "case": g.case,
        "source": g.source,
        "channel": channel,
        "revision": g.revision,
        "rules": panel,
        "probes": diagnostics(g, channel),
        "review": plan(panel),
        "suggestions": proposals,
        "history": history,
        "model": WEIGHTS if rank is neural_rank else None,
        "retrieval": "direct"
        if isinstance(rank, DirectLookup)
        else "symbolic_then_mlp"
        if rank is neural_rank
        else "manual"
        if rank is None
        else "custom",
        "register": register.digest if register else None,
        "graph": list(g.edges()),
        "missing": outstanding,
        "events": [
            {
                "uid": e.uid,
                "event": e.eid,
                "activity": e.act,
                "owner": e.owner,
                "time": e.values.get("time:timestamp"),
                "lifecycle": e.life,
                "attributes": {k: e.values.get(k) for k in FIELDS.get(e.act, ())},
            }
            for e in g.events
        ],
        "legal_verdict": None,
    }
