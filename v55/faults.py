"""Beyond missing data. Fixed observable selectors. Simulated registers never touch production."""

from collections import defaultdict

import pandas as pd

from src.loan_v3 import common as c
from v5.graph import (
    ACT,
    CASE,
    CREATE,
    CREATED,
    LIFE,
    LINKABLE,
    SENT,
    TIME,
    Graph,
    check_link,
    encode,
    key,
    sha,
)
from v40.provenance import trace
from v52.controls import YES, visible

from . import feedback, policy

RATES = (5, 10, 20, 30, 50)
SEEDS = (401, 402, 403)
DOCUMENTS = {"F13", "F16", "F17"}
NEW = tuple("F" + str(i) for i in range(10, 19))
FIELDS = (ACT, TIME, CASE, LIFE, "EventID", "OfferID")
SOURCE = key("synthetic-v55-register-only")


def graph(rows):
    return Graph.build(visible(rows), key("blind-view"))


def swap(rows, left, right, events):
    """Swap a suffix of two offer histories. Keep their creation facts intact."""
    mapping = {left: right, right: left}
    return [
        r | {"OfferID": mapping[r["OfferID"]]}
        if r["EventID"] in events and r.get("OfferID") in mapping
        else r
        for r in rows
    ]


def candidates(rows):
    plans = defaultdict(list)
    g = graph(rows)
    roots = g.members(policy.APP)
    offers = g.members(CREATE)
    for e in offers:
        if g.issue(e):
            continue
        if type(e.values.get("CreditScore")) in (int, float):
            plans["F10"].append((e.eid,))
        if any(
            type(e.values.get(f)) in (int, float)
            for f in ("MonthlyCost", "OfferedAmount")
        ):
            plans["F11"].append((e.eid,))
        plans["F15"].append((e.eid,))
        formed = [
            s for s in g.offers[e.eid] if s.act == CREATED and not g.issue(s, True)
        ]
        sent = [
            s for s in g.offers[e.eid] if s.act == SENT and policy.valid_dispatch(g, s)
        ]
        if len(formed) == len(sent) == 1 and formed[0].time < sent[0].time:
            for f in DOCUMENTS:
                plans[f].append((sent[0].eid,))
    if len(roots) == 1 and not g.issue(roots[0]):
        for e in g.events:
            if (
                e.act == "W_Call after offers"
                and not g.issue(e)
                and e.time > roots[0].time
            ):
                plans["F12"].append((e.eid,))
            if (
                e.act == "A_Concept"
                and e.eid
                and roots[0].values.get(policy.AMOUNT) is not None
            ):
                plans["F14"].append((e.eid,))
    for i, left in enumerate(offers):
        for right in offers[i + 1 :]:
            if g.issue(left) or g.issue(right):
                continue
            pair = (left.eid, right.eid)
            if not all(any(e.act in LINKABLE for e in g.offers[o]) for o in pair):
                continue
            common = [
                e
                for e in g.events
                if e.act in LINKABLE
                and e.owner in pair
                and e.time is not None
                and e.time > max(left.time, right.time)
            ]
            for j in range(len(common)):
                events = tuple(e.eid for e in common[j:])
                alt = graph(swap(rows, *pair, events))
                if all(
                    not check_link(h, e, e.owner, confirm=True)
                    for h in (g, alt)
                    for e in h.events
                    if e.owner in pair and e.act in LINKABLE
                ):
                    plans["F18"].append((*pair, events))
                    break
    return plans


def mutate(rows, fault, target):
    eid = target[0]
    if fault == "F18":
        return swap(rows, *target)
    if fault == "F15":
        return [r for r in rows if r["EventID"] != eid and r.get("OfferID") != eid]
    if fault in DOCUMENTS:
        return [r for r in rows if r["EventID"] != eid]
    root = next((r for r in rows if r[ACT] == policy.APP), None)
    result = []
    for r in rows:
        if r["EventID"] == eid:
            if fault == "F10":
                r = r | {"CreditScore": 0.0 if r["CreditScore"] > 0 else 688.0}
            elif fault == "F11":
                fields = [
                    k
                    for k in ("MonthlyCost", "OfferedAmount")
                    if type(r.get(k)) in (float, int)
                ]
                if len(target) > 1 and target[1] in (401, 402):
                    fields = [fields[(target[1] - 401) % len(fields)]]
                r = r | {k: 0.0 if r[k] > 0 else 1.0 for k in fields}
            elif fault == "F12":
                r = r | {
                    TIME: (pd.Timestamp(root[TIME]) - pd.Timedelta(days=1)).isoformat()
                }
            elif fault == "F14":
                r = r | {policy.AMOUNT: float(root[policy.AMOUNT]) + 1}
            else:
                raise ValueError("Unknown fault")
        result.append(r)
    return result


def grid(logs, smoke=False):
    by_fault = defaultdict(dict)
    for cid, rows in logs.items():
        for fault, choices in candidates(rows).items():
            by_fault[fault][cid] = choices
    for fault in NEW:
        pool = by_fault[fault]
        for seed in SEEDS[:1] if smoke else SEEDS:
            order = sorted(pool, key=lambda cid: key(seed, fault, cid))
            choices = {
                cid: min(pool[cid], key=lambda pos: key(fault, seed, cid, pos))
                for cid in order
            }
            for rate in (50,) if smoke else RATES:
                chosen = order[: (len(order) * rate + 99) // 100]
                yield (
                    f"{fault}/{rate}/{seed}",
                    {
                        cid: choices[cid] + ((seed,) if fault == "F11" else ())
                        for cid in chosen
                    },
                    len(pool),
                )


def challenge(rows, fault, target):
    """Redact one genuine dispatch. Query both R05 and R09, in isolation per pair."""
    data = mutate(rows, fault, target)
    missing = next(r for r in rows if r["EventID"] == target[0])
    witness = {k: missing[k] for k in FIELDS}
    witness[TIME] = pd.Timestamp(witness[TIME]).isoformat()
    cid = missing[CASE]
    if fault == "F13":
        witness[CASE] = key("foreign", cid)
    record = policy.assess(data)
    queue = {}
    addresses = []
    graph_data = graph(data)
    index = {e.uid: e for e in graph_data.events}
    for rule in ("R05", "R09"):
        item = record["pending"].get(rule)
        if not item or item["state"] != "UNKNOWN":
            return "no_open_pair"
        pair = (c.key(cid), rule)
        task = next(
            (
                t
                for t in item["tasks"]
                if t["source"] == "dispatch"
                and index[t["event"]].owner == missing["OfferID"]
            ),
            None,
        )
        if not task:
            return "no_matching_anchor"
        queue[pair] = item | {"case_key": pair[0], "view_key": c.key(cid, trace(data))}
        addresses.append({k: (queue[pair] | task)[k] for k in feedback.LOCATION})
    fact = {
        "document": "simulated",
        "source": "dispatch",
        "witness": witness,
        "addresses": addresses,
    }
    facts = [fact]
    if fault == "F16":
        shifted = (pd.Timestamp(witness[TIME]) + pd.Timedelta(seconds=1)).isoformat()
        facts.append(fact | {"document": "other", "witness": witness | {TIME: shifted}})
    raw = encode(
        {"issuer": "simulation", "facts": facts, "source_sha256": SOURCE}
    ).encode()
    reply = encode(
        {
            "reviewer": "test",
            "register_sha256": sha(raw),
            "documents": [x["document"] for x in facts],
        }
    ).encode()
    try:
        groups, _, _ = feedback._intake(raw, sha(raw), reply, source_sha256=SOURCE)
        result = feedback._case(data, cid, groups, queue, {r["EventID"] for r in data})
    except ValueError as exc:
        if (fault, str(exc)) in {
            ("F13", "Cross-case evidence"),
            ("F16", "Conflicting event ID"),
        }:
            return "correct_rejection"
        return "other_rejection"
    if fault != "F17":
        return "unexpected_acceptance"
    if len(result) != 2 or not all(
        any(t.get("cited_for_bound_anchor") for t in b["documents"]) for b in result
    ):
        return "uncited"
    return (
        "both_resolved"
        if all(b["after"] == YES for b in result)
        else "both_cited_still_pending"
    )
