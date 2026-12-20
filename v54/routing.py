"""Exploratory review routing. Only visible events enter this module."""

from v5.graph import DAY, LINKABLE, ONLINE, SENT, Graph, check_link, key
from v5.reconciliation import reconcile
from v5.symbolic import evaluate, identity_issue
from v52.controls import NO, UNK, visible
from v53.policy import FAMILY, LINKS, PAIRS, assess, decide

POSITIVE = LINKS | PAIRS | {"existence"}


def clues(g, code, event, blocked):
    """Describe recorded facts only. An alternative never substitutes for the required channel."""
    rule = g.rules[code]
    if event is None or identity_issue(g, event):
        return []
    if code == "R20":
        values = [e.values.get(rule.guard[0]) for e in g.events]
        if (
            len(g.members(rule.a)) == 1
            and event.act == rule.a
            and all(type(v) in (float, int) and v == values[0] for v in values)
            and values[0] <= 0
        ):
            return [("nonpositive_request", event.pos + 1)]
        return []
    if g.issue(event, event.act in LINKABLE) or event.owner in blocked:
        return []
    if code == "R12":
        # No inference that any abort belongs to a particular call instance.
        return [
            ("earlier_abort", e.pos + 1)
            for e in g.members(rule.a)
            if e.life == "ate_abort"
            and e.time is not None
            and e.time < event.time
            and e.eid
            and g.one(e.eid) is e
        ]
    if SENT not in (rule.a, rule.b):
        return []
    out = []
    for e in g.events:
        if e.act not in (SENT, ONLINE) or e.owner in blocked or not e.owner:
            continue
        if FAMILY[code] in LINKS and e.owner != event.owner:
            continue
        if check_link(g, e, e.owner, confirm=True):
            continue
        delta = (e.time - event.time) if rule.b == SENT else (event.time - e.time)
        if delta <= 0:
            continue
        if e.act == ONLINE:
            out.append(("online_only", e.pos + 1))
        if rule.days is not None and delta > rule.days * DAY:
            out.append(("outside_window", e.pos + 1))
    return out


def route_full(rows):
    if not rows:
        return assess([])["decisions"], {}, set(), {}
    g = Graph.build(visible(rows), key("blind-view"))
    blocked, _ = reconcile(g, None)
    panel = evaluate(g, blocked=blocked)
    verdicts, details, review = decide(g, panel, blocked)
    index = {e.uid: e for e in g.events}
    work, baseline = {}, set()
    for code, verdict in verdicts.items():
        if verdict in (UNK, "CONFLICT") and panel[code]["status"] == NO:
            baseline.add(code)
        if (
            verdict != UNK
            or FAMILY[code] not in POSITIVE
            or "no_recorded_witness" not in details[code]["reasons"]
        ):
            continue
        tasks = []
        for a in panel[code]["anchors"]:
            if a["reason"] != "no_recorded_witness":
                continue
            event = index.get(a["anchor"])
            rule = g.rules[code]
            source = (
                "dispatch"
                if SENT in (rule.a, rule.b)
                else "call_log"
                if code == "R12"
                else "application"
                if code == "R20"
                else "events_" + code
            )
            # Only merge lookups within one case, source and validated target.
            target = "application"
            if FAMILY[code] in LINKS:
                target = (
                    "offer_" + key(g.case, a["owner"])
                    if (
                        a["owner"]
                        and a["owner"] not in blocked
                        and g.origin(a["owner"])
                        and not g.issue(g.origin(a["owner"]))
                    )
                    else "unbound_" + key(code, a["anchor"])
                )
            tasks.append(
                {
                    "source": source,
                    "target": target,
                    "anchor": event.pos + 1 if event else None,
                    "event": event.uid if event else None,
                    "activity": event.act if event else None,
                    "window_days": rule.days,
                    "context": clues(g, code, event, blocked),
                    "state": verdict,
                }
            )
        if tasks:
            work[code] = {
                "priority": all(t["context"] for t in tasks)
                and set(details[code]["reasons"]) == {"no_recorded_witness"},
                "tasks": tasks,
            }
    pending = {}
    digest = key(details)
    for code, state in verdicts.items():
        if state not in (UNK, "CONFLICT"):
            continue
        flagged = work.get(code)
        tasks = list(flagged["tasks"]) if flagged else []
        # Preserve any extra pending anchors even for a mixed-evidence pair.
        covered = {t["event"] for t in tasks}
        for demand in review["demands"]:
            if demand["rule"] != code or demand["anchor"] in covered:
                continue
            event = index.get(demand["anchor"])
            tasks.append(
                {
                    "source": "review_" + code,
                    "target": "check_" + demand["anchor"],
                    "anchor": event.pos + 1 if event else None,
                    "event": event.uid if event else None,
                    "activity": event.act if event else None,
                    "window_days": g.rules[code].days,
                    "context": [],
                    "state": state,
                    "requirements": demand["requirements"],
                }
            )
        if not tasks:
            raise ValueError("No actionable request for " + code)
        pending[code] = {
            "rule": code,
            "state": state,
            "trace_flag": code in baseline,
            "tier": 0
            if flagged and flagged["priority"]
            else 1
            if code in baseline
            else 2,
            "reasons": details[code]["reasons"],
            "proof_digest": digest,
            "tasks": tasks,
            "missing_witness": bool(flagged),
        }
    return verdicts, work, baseline, pending


def route(rows):
    return route_full(rows)[:3]


def queue_rows(cid, uid, pending):
    for pair in pending.values():
        tasks = [
            dict(t, lookup=key(cid, t["source"], t["target"])) for t in pair["tasks"]
        ]
        yield dict(pair, case_key=cid, view_key=uid, tasks=tasks)
