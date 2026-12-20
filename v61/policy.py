"""Extend only status-only P2 payloads. No private reason or hidden path is queried."""
from v5.graph import (ACCEPT, CASE, CREATE, INCOMPLETE, ONLINE, PENDING, SENT,
                      identifier)
from v52.controls import YES, UNK
from v55.policy import APP, AMOUNT, CONFLICT
from v60 import RULES
from v60.policy import Review as BaseReview

CALL, VALIDATE = "W_Call after offers", "A_Validating"


def complete(e):
    return e.time is not None and e.life == "complete" and (
        e.act != CREATE or identifier(e.values.get("OfferID")) in (None, e.eid))


def local_fact(code, state, events):
    """Input is the same ordered view used for local E aliases. One bounded witness."""
    if state not in (YES, UNK, CONFLICT):
        return
    if code == "R12":
        # A phone task can have many lifecycle transitions. Only a real completion
        # can support a positive call fragment. Prefer a gap over a fragment.
        for a in (e for e in events if e.act == VALIDATE and complete(e)):
            before = [e for e in events if e.time is not None and e.time < a.time]
            calls = [e for e in before if e.act == CALL]
            done = [e for e in calls if complete(e)]
            phases = [e for e in calls if e.life in INCOMPLETE]
            if state != YES:
                if not done and phases:
                    return "call_lifecycle", (phases[-1], a)
                if done:
                    return "call_context", (done[-1], a)
            elif done:
                return "call_pair", (done[-1], a)
            for sent in reversed(before):
                if sent.act in (SENT, ONLINE) and complete(sent):
                    origin = next((o for o in before if o.act == CREATE and complete(o)
                                   and o.eid == sent.owner and o.time < sent.time), None)
                    if origin:
                        return "dispatch_window", (origin, sent, a)
    if code == "R17" and state == UNK:
        for p in (e for e in events if e.act == PENDING and complete(e)):
            accepted = [e for e in events if e.act == ACCEPT and complete(e)
                        and e.time <= p.time]
            if len(accepted) != 1 or accepted[0].time == p.time:
                continue
            a = accepted[0]
            offers = [o for o in events if o.act == CREATE and complete(o)
                      and o.time < a.time]
            recorded = next((o for o in offers if o.eid == a.owner), None)
            if not recorded or (p.owner and p.owner != a.owner):
                continue
            # A recorded edge is not a certified edge. Never read CreditScore here.
            if len(offers) > 1:
                other = next(o for o in offers if o != recorded)
                return "compare_links", (recorded, other, a, p)
            return "check_file", (recorded, a, p)
    if code == "R20" and state == UNK:
        for e in events:
            x = e.values.get(AMOUNT)
            if e.act == APP and complete(e) and (x is None or
                    (type(x) in (int, float) and x <= 0)):
                return "application_record", (e,)
    if code == "R21" and state == YES:
        for e in events:
            x = e.values.get("MonthlyCost")
            if e.act == CREATE and complete(e) and type(x) in (int, float) and x > 0:
                return "one_cost", (e,)


class Review(BaseReview):
    def release(self, code, grant):
        out = super().release(code, grant)
        if (out["kind"] != "status" or code == "R15" or grant.level(self.graph.case) != "P2"
                or out["status"] not in (YES, UNK, CONFLICT)):
            return out
        events = self.allowed(grant)
        found = local_fact(code, out["status"], events)
        if not found:
            return out
        fact, path = found
        refs = {e: f"E{i}" for i, e in enumerate(events, 1)}
        # 'kind' continues to describe the original whole-rule proof only.
        return dict(out, support={
            "scope": "partial" if out["status"] == YES else "diagnostic",
            "fact": fact,
            "refs": [{"ref": refs[e], "activity": e.act} for e in path],
        })


def explain(rows, code, grant):
    if (not rows or code not in RULES or not grant.level(rows[0].get(CASE))
            or any(row.get(CASE) != grant.case for row in rows)):
        return {"kind": "withheld"}
    return Review(rows).release(code, grant)
