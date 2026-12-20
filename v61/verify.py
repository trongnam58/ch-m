"""Read back the wire format independently of the path finder, before counting it."""
from v5.graph import ACCEPT, CREATE, PENDING, SENT, ONLINE, identifier
from v55.policy import APP, AMOUNT

TARGETS = {
    "call_lifecycle": ("R12", ("W_Call after offers", "A_Validating")),
    "call_context": ("R12", ("W_Call after offers", "A_Validating")),
    "call_pair": ("R12", ("W_Call after offers", "A_Validating")),
    "dispatch_window": ("R12", (CREATE, (SENT, ONLINE), "A_Validating")),
    "check_file": ("R17", (CREATE, ACCEPT, PENDING)),
    "compare_links": ("R17", (CREATE, CREATE, ACCEPT, PENDING)),
    "application_record": ("R20", (APP,)),
    "one_cost": ("R21", (CREATE,)),
}


def verified(payload, view):
    s = payload["support"]
    code, state = payload["rule"], payload["status"]
    fact = s["fact"]
    if (payload["kind"] != "status" or "evidence" in payload
            or set(s) != {"fact", "scope", "refs"} or fact not in TARGETS):
        return False
    expected, acts = TARGETS[fact]
    if code != expected or len(s["refs"]) != len(acts):
        return False
    if state == "SATISFIED":
        if s["scope"] != "partial" or fact not in {"call_pair","dispatch_window","one_cost"}:
            return False
    elif (s["scope"] != "diagnostic" or fact in {"call_pair","one_cost"}
          or not (state == "UNKNOWN" or (state == "CONFLICT" and code == "R12"))):
        return False
    aliases = {f"E{i}": e for i,e in enumerate(view, 1)}
    path = []
    for ref, want in zip(s["refs"], acts):
        e = aliases.get(ref.get("ref"))
        if (not e or e in path or e.time is None or not e.eid
                or ref != {"ref": ref["ref"], "activity": e.act}
                or e.act not in (want if isinstance(want,tuple) else (want,))):
            return False
        if e.act == CREATE and identifier(e.values.get("OfferID")) not in (None,e.eid):
            return False
        path.append(e)
    if fact == "call_lifecycle":
        x,y = path
        return (x.life in {"start","schedule","ate_abort","suspend","resume"}
                and y.life == "complete" and x.time < y.time and not any(
                    t.act == x.act and t.life == "complete" and t.time is not None
                    and t.time < y.time for t in view))
    if any(e.life != "complete" for e in path):
        return False
    if fact == "dispatch_window":
        x,y,z = path
        return x.eid == y.owner and x.time < y.time < z.time
    if code == "R12":
        return path[0].time < path[1].time
    if code == "R17":
        *offers, a, p = path
        return (a.owner == offers[0].eid and p.owner in (None,a.owner)
                and all(o.time < a.time < p.time for o in offers)
                and sum(t.act == ACCEPT and t.life == "complete" and t.time is not None
                        and t.time <= p.time for t in view) == 1
                and (fact != "check_file" or not any(t.act == CREATE and t not in offers
                     and t.time is not None and t.time < a.time and t.life == "complete"
                     and identifier(t.values.get("OfferID")) in (None,t.eid) for t in view)))
    x = path[0].values.get(AMOUNT if code == "R20" else "MonthlyCost")
    if code == "R20":
        return x is None or (type(x) in (float,int) and x <= 0)
    return type(x) in (float,int) and x > 0
