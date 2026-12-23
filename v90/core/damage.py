"""The benchmark errors: F1 to F9 and F10 to F18, drawn over a whole cohort.

Every draw depends only on a seed, the family and the case, so the same cohort always gives
the same damaged logs. F13, F16 and F17 damage supporting documents, not the log, and are
left out. Nothing here reads a reference label.
"""

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence

import pandas as pd

from .graph import (
    ACCEPT,
    ACT,
    CANCEL,
    CREATE,
    CREATED,
    LIFE,
    LINKABLE,
    ONLINE,
    REFUSE,
    SENT,
    TIME,
    Graph,
    check_link,
    key,
    scalar,
)
from .sql import visible

RATES = (5, 10, 20, 30, 50)
SEEDS = (401, 402, 403)
COMMON = tuple(f"F{i}" for i in range(1, 10))
EXTENDED = ("F10", "F11", "F12", "F14", "F15", "F18")
APP, AMOUNT = "A_Create Application", "case:RequestedAmount"
CALLS = ("W_Call incomplete files", "W_Call after offers")
RETURN = "O_Returned"
TERMS = ("MonthlyCost", "CreditScore", "OfferedAmount", "Selected", "NumberOfTerms")
TARGETS = frozenset(
    (
        *("A_Concept", "A_Denied", APP, "A_Validating", "A_Accepted", "A_Cancelled", "A_Pending"),
        *(CREATE, CREATED, ACCEPT, CANCEL, SENT, ONLINE, REFUSE, RETURN),
        *CALLS,
    )
)


def clean(v: object) -> str | None:
    return str(v).strip() if pd.notna(v) and str(v).strip() else None


def trace(rows: Sequence[Mapping]) -> str:
    """Names a log by its events, whatever their order."""
    return key(sorted(key({k: scalar(x) for k, x in r.items() if k != "_position"}) for r in rows))


# F1 to F9


def _common_targets(rows: Sequence[Mapping], fault: str) -> Iterator[tuple]:
    """(position, other offers) of every event this error can hit; accepted offers for F8 and F9."""
    sources = {r["EventID"]: r[TIME] for r in rows if r[ACT] == CREATE}
    for row in rows:
        act = row[ACT]
        if act not in TARGETS:
            continue
        owner = clean(row.get("OfferID"))
        if fault == "F3" and (act not in CALLS or row[LIFE].lower() != "complete"):
            continue
        if fault == "F5" and act != CREATE:
            continue
        if fault not in ("F2", "F8", "F9"):
            yield row["_position"], ()
            continue
        if not owner or owner not in sources or (fault != "F2" and act != ACCEPT):
            continue
        group = (
            [row]
            if fault == "F2"
            else [
                t
                for t in rows
                if clean(t.get("OfferID")) == owner
                and t[ACT] == RETURN
                and t[TIME] < row[TIME]
                and t[LIFE].lower() == "complete"
            ]
        )
        if not group:
            continue
        cutoff = min(t[TIME] for t in [row, *group])
        if other := sorted(k for k, t in sources.items() if k != owner and t < cutoff):
            yield row["_position"], tuple(other)


def _common_grid(logs: Mapping) -> Iterator[tuple[str, dict]]:
    for fault in COMMON:
        pool = [(cid, i, options) for cid, x in logs.items() for i, options in _common_targets(x, fault)]
        for seed in SEEDS:
            order = sorted(pool, key=lambda item: key(seed, fault, item[0], item[1]))
            for rate in RATES:
                subset = defaultdict(dict)
                for cid, i, options in order[: (len(order) * rate + 50) // 100]:
                    subset[cid][i] = (
                        options[int(key(seed, cid, i)[:8], 16) % len(options)] if options else None
                    )
                yield f"{fault}/{rate}/{seed}", dict(subset)


def _hit(r: Mapping, fault: str, other: str | None) -> Mapping:
    """One chosen event after an error that keeps it."""
    if fault in ("F2", "F8", "F9"):
        return r | {"OfferID": other}
    if fault == "F3":
        return r | {LIFE: "schedule"}
    if fault == "F4":
        return r | {TIME: None}
    if fault == "F5":
        return r | dict.fromkeys(TERMS)
    raise ValueError("Bad intervention")


def _blank(rows: list, count: int, seed: int) -> list:
    """F7 also takes `count` offer links and `count` times away."""
    rows = list(rows)
    linked = [i for i, r in enumerate(rows) if clean(r.get("OfferID"))]
    for field, eligible in (("OfferID", linked), (TIME, range(len(rows)))):
        for i in sorted(eligible, key=lambda i: key(seed, field, rows[i]["EventID"]))[:count]:
            rows[i] = rows[i] | {field: None}
    return rows


def _common(rows: list, fault: str, selected: Mapping, seed: int) -> list:
    swaps = {}
    if fault in ("F8", "F9"):
        chosen = (r for r in rows if r["_position"] in selected)
        swaps = {clean(r.get("OfferID")): (selected[r["_position"]], r[TIME]) for r in chosen}
    offset = max(r["_position"] for r in rows) + 1
    changed = []
    for r in rows:
        pos, owner = r["_position"], clean(r.get("OfferID"))
        if pos in selected:
            if fault in ("F1", "F7"):
                continue
            if fault == "F6":
                changed.append(r)
                life = "complete" if r[LIFE].lower() != "complete" else "suspend"
                r = r | {"_position": offset, LIFE: life}
                offset += 1
            else:
                r = _hit(r, fault, selected[pos])
        elif (
            r[ACT] == RETURN
            and owner in swaps
            and r[TIME] < swaps[owner][1]
            and r[LIFE].lower() == "complete"
        ):
            if fault == "F9":
                continue
            r = r | {"OfferID": swaps[owner][0]}
        changed.append(r)
    return _blank(changed, len(selected), seed) if fault == "F7" else changed


# F10 to F18


def _graph(rows: Sequence[Mapping]) -> Graph:
    return Graph.build(visible(rows), key("blind-view"))


def _number(v: object) -> bool:
    return type(v) in (int, float)


def _swap(rows: Sequence[Mapping], left: str, right: str, events: Sequence) -> list:
    """Swap a suffix of two offer histories. Keep their creation facts intact."""
    mapping = {left: right, right: left}
    return [
        r | {"OfferID": mapping[r["OfferID"]]}
        if r["EventID"] in events and r.get("OfferID") in mapping
        else r
        for r in rows
    ]


def _swappable(rows: Sequence[Mapping], g: Graph) -> Iterator[tuple]:
    """Pairs of offers whose later events can trade places without breaking any link check."""
    offers = g.members(CREATE)
    for i, left in enumerate(offers):
        for right in offers[i + 1 :]:
            if g.issue(left) or g.issue(right):
                continue
            pair = (left.eid, right.eid)
            if not all(any(e.act in LINKABLE for e in g.offers[o]) for o in pair):
                continue
            late = [
                e
                for e in g.events
                if e.act in LINKABLE
                and e.owner in pair
                and e.time is not None
                and e.time > max(left.time, right.time)
            ]
            for j in range(len(late)):
                events = tuple(e.eid for e in late[j:])
                if all(
                    not check_link(h, e, e.owner, confirm=True)
                    for h in (g, _graph(_swap(rows, *pair, events)))
                    for e in h.events
                    if e.owner in pair and e.act in LINKABLE
                ):
                    yield *pair, events
                    break


def _extended_targets(rows: Sequence[Mapping]) -> dict[str, list]:
    plans = defaultdict(list)
    g = _graph(rows)
    roots = g.members(APP)
    for e in g.members(CREATE):
        if g.issue(e):
            continue
        if _number(e.values.get("CreditScore")):
            plans["F10"].append((e.eid,))
        if any(_number(e.values.get(f)) for f in ("MonthlyCost", "OfferedAmount")):
            plans["F11"].append((e.eid,))
        plans["F15"].append((e.eid,))
    if len(roots) == 1 and not g.issue(roots[0]):
        for e in g.events:
            if e.act == CALLS[1] and not g.issue(e) and e.time > roots[0].time:
                plans["F12"].append((e.eid,))
            if e.act == "A_Concept" and e.eid and roots[0].values.get(AMOUNT) is not None:
                plans["F14"].append((e.eid,))
    if swaps := list(_swappable(rows, g)):
        plans["F18"] = swaps
    return plans


def _wrong_value(r: Mapping, fault: str, target: tuple, root: Mapping) -> Mapping:
    if fault == "F10":
        return r | {"CreditScore": 0.0 if r["CreditScore"] > 0 else 688.0}
    if fault == "F11":
        fields = [k for k in ("MonthlyCost", "OfferedAmount") if _number(r.get(k))]
        if len(target) > 1 and target[1] in (401, 402):
            fields = [fields[(target[1] - 401) % len(fields)]]
        return r | {k: 0.0 if r[k] > 0 else 1.0 for k in fields}
    if fault == "F12":
        return r | {TIME: (pd.Timestamp(root[TIME]) - pd.Timedelta(days=1)).isoformat()}
    if fault == "F14":
        return r | {AMOUNT: float(root[AMOUNT]) + 1}
    raise ValueError("Unknown fault")


def _extended(rows: Sequence[Mapping], fault: str, target: tuple) -> list:
    if fault == "F18":
        return _swap(rows, *target)
    eid = target[0]
    if fault == "F15":
        return [r for r in rows if r["EventID"] != eid and r.get("OfferID") != eid]
    root = next((r for r in rows if r[ACT] == APP), None)
    return [_wrong_value(r, fault, target, root) if r["EventID"] == eid else r for r in rows]


def _extended_grid(logs: Mapping, smoke: bool) -> Iterator[tuple[str, dict]]:
    by_fault = defaultdict(dict)
    for cid, rows in logs.items():
        for fault, choices in _extended_targets(rows).items():
            by_fault[fault][cid] = choices
    for fault in EXTENDED:
        pool = by_fault[fault]
        for seed in SEEDS[:1] if smoke else SEEDS:
            order = sorted(pool, key=lambda cid: key(seed, fault, cid))
            extra = (seed,) if fault == "F11" else ()  # the seed picks the field to flip
            choices = {
                cid: min(pool[cid], key=lambda pos: key(fault, seed, cid, pos)) + extra for cid in order
            }
            for rate in (50,) if smoke else RATES:
                chosen = order[: (len(order) * rate + 99) // 100]
                yield f"{fault}/{rate}/{seed}", {cid: choices[cid] for cid in chosen}


def _views(logs: Mapping) -> dict[str, tuple]:
    return {key(cid): (key(cid, trace(rows)), visible(rows)) for cid, rows in logs.items()}


def scenarios(logs: Mapping, smoke: bool = False) -> Iterator[tuple[str, dict]]:
    """(name, hashed case -> (view id, visible events)). The clean logs come first."""
    yield "clean", _views(logs)
    for name, chosen in _common_grid(logs):
        fault, rate, seed = name.split("/")
        if smoke and (rate, seed) != ("50", "401"):
            continue
        hit = {c: _common(rows, fault, chosen[c], int(seed)) for c, rows in logs.items() if c in chosen}
        yield name, _views(hit)
    for name, chosen in _extended_grid(logs, smoke):
        fault = name.split("/")[0]
        yield name, _views({c: _extended(logs[c], fault, target) for c, target in chosen.items()})
