"""A second reading of the 22 rules, checked by PM4Py's DECLARE conformance checker.

Written from the English rule descriptions, the template names and the DECLARE definitions only.
Written before opening v90/core/sql.py, v90/logic/ or any other checker. This file imports nothing
from the project. It decides only WHICH events a rule talks about (which offer, which time window,
which data condition); whether the template holds is decided by pm4py.conformance_declare.

Known beforehand from project notes, so not blind on these points: finished calls only (R12),
offer by offer (R16), rules R11 and R22 do not apply when no offer is open at the cancellation.
Profile "text" therefore takes R12 literally (any row of that activity); profile "documented"
adds the conventions that the project has published in prose.
"""
import json
import sys
import warnings

import pandas as pd
import pm4py

warnings.filterwarnings("ignore")
C, A, T, L = "case:concept:name", "concept:name", "time:timestamp", "lifecycle:transition"
CREATE, SENT = "O_Create Offer", "O_Sent (mail and online)"
YES, NO, NA = "SATISFIED", "VIOLATION", "INACTIVE"
PAIR = {"R01": ("precedence", "A_Create Application", "A_Concept"),
        "R03": ("chainresponse", "O_Accepted", "A_Pending"),
        "R04": ("chainprecedence", CREATE, "O_Created"),
        "R08": ("response", "A_Accepted", CREATE),
        "R10": ("noncoexistence", "A_Cancelled", "A_Pending"),
        "R12": ("precedence", "W_Call after offers", "A_Validating")}
OFFER = {"R05": ("response", "O_Created", SENT), "R07": ("precedence", SENT, "O_Accepted"),
         "R09": ("response", CREATE, SENT)}


def holds(names, template, *acts):
    """PM4Py decides. One trace, one constraint."""
    log = pd.DataFrame({C: "t", A: names, T: pd.date_range("2020", periods=len(names), freq="s", tz="UTC")})
    key = acts[0] if len(acts) == 1 else tuple(acts)
    model = {template: {key: {"support": 1, "confidence": 1}}}
    return pm4py.conformance_declare(log, model)[0]["is_fit"]


def check(names, template, *acts):
    active = {"precedence": acts[-1:], "chainprecedence": acts[-1:]}.get(template, acts[:1])
    return NA if not set(active) & set(names) else YES if holds(names, template, *acts) else NO


def worst(verdicts):
    v = list(verdicts)
    return NO if NO in v else YES if YES in v else NA


def judge(g, documented=False):
    """g: the rows of one application, in time order."""
    g = g.sort_values(T, kind="stable").reset_index(drop=True)
    names = g[A].tolist()
    first = lambda act: names.index(act) if act in names else None
    offer_of = g["OfferID"].where(g[A] != CREATE, g["EventID"])
    offers = {o: g[offer_of == o] for o in offer_of[g[A].str.startswith("O_")].dropna().unique()}
    out = {}

    for code, (template, a, b) in PAIR.items():
        rows = names
        if documented and code == "R12":  # published convention: a call counts when completed
            rows = g[(g[A] != a) | (g[L] == "complete")][A].tolist()
        out[code] = check(rows, template, a, b)
    for code, (template, a, b) in OFFER.items():
        out[code] = worst(check(o[A].tolist(), template, a, b) for o in offers.values())

    # "must not subsequently follow" / "must not precede": the other part of the trace is free of it.
    i = first("A_Denied")
    out["R02"] = NA if i is None else YES if holds(names[i:], "absence", "A_Pending") else NO
    i = len(names) - 1 - names[::-1].index("A_Pending") if "A_Pending" in names else None
    out["R06"] = NA if i is None else YES if holds(names[: i + 1], "absence", "O_Refused") else NO

    # Data conditions: an event that meets the condition gets a name of its own.
    def marked(rows, act, field, ok):
        return [n + "*" if n == act and ok(v) else n for n, v in zip(rows[A], rows[field])]

    pos = lambda v: pd.notna(v) and v > 0
    raise_ = lambda v: v == "Limit raise"
    create = "A_Create Application"
    out["R13"] = check(marked(g, create, "case:ApplicationType", raise_), "response", create + "*", "A_Accepted")
    out["R14"] = check(marked(g, CREATE, "OfferedAmount", pos), "precedence", CREATE + "*", "A_Pending")
    out["R17"] = check(marked(g, CREATE, "CreditScore", pos), "precedence", CREATE + "*", "A_Pending")
    out["R19"] = check(marked(g, CREATE, "Selected", lambda v: v is True or v == True), "precedence",  # noqa: E712
                       CREATE + "*", "A_Pending")
    out["R18"] = worst(check(marked(o, CREATE, "NumberOfTerms", pos), "precedence", CREATE + "*", SENT)
                       for o in offers.values())
    # Every such event must meet the condition: none may be left without the mark.
    for code, act, field in (("R20", create, "case:RequestedAmount"), ("R21", CREATE, "MonthlyCost")):
        m = marked(g, act, field, pos)
        out[code] = NA if act not in names else YES if holds(m, "absence", act) else NO

    # Deadlines: only the events inside the window are shown to the checker.
    def days(late, early):  # "calendar days"
        return (late - early) / pd.Timedelta(days=1) if documented else (late.date() - early.date()).days

    def recent(rows, act, limit):  # each `act` needs a sending at most `limit` days before it
        for i in [i for i, n in enumerate(rows[A]) if n == act]:
            t = rows[T].iloc[i]
            yield check([n for n, s in zip(rows[A][: i + 1], rows[T]) if days(t, s) <= limit], "precedence", SENT, act)

    out["R15"] = worst(recent(g, "A_Cancelled", 14))
    out["R16"] = worst(v for o in offers.values() for v in recent(o, "O_Cancelled", 30))
    out["R11"] = out["R22"] = NA
    i = first("A_Cancelled")
    if i is not None:
        t = g[T][i]
        closed = {"O_Cancelled", "O_Refused"}
        still = [o for o in offers.values() if (o[T] < t).any() and not closed & set(o[A][o[T] < t])]
        after = [o[o[T] > t] for o in still]
        out["R11"] = worst(check(["A_Cancelled", *o[A]], "response", "A_Cancelled", "O_Cancelled") for o in after)
        out["R22"] = worst(check(["A_Cancelled", *(n for n, s in zip(o[A], o[T]) if days(s, t) <= 30)],
                                 "response", "A_Cancelled", "O_Cancelled") for o in after)
    return dict(sorted(out.items()))


if __name__ == "__main__":
    pm4py.util.constants.SHOW_PROGRESS_BAR = False
    key = json.load(open(sys.argv[1] + "/dev_ids.json"))
    raw = pd.read_parquet(sys.argv[1] + "/dev_raw.parquet")
    said = {p: {key[c]: judge(g, p == "documented") for c, g in raw.groupby(C)} for p in ("text", "documented")}
    json.dump(said, open(sys.argv[1] + "/second.json", "w"), indent=0)
    print({p: len(v) for p, v in said.items()})
