"""Pre-specified interventions. Only the perturbed event stream reaches a checker."""

import math
from collections import defaultdict
from dataclasses import replace

from src.loan_v3.common import key

from . import PLAN
from . import model as m

CHILD = (m.CREATED, m.ACCEPT, m.CANCEL, m.SENT, m.ONLINE)
SCOPE = (m.CREATE, *CHILD)


def eligible(rows, fault):
    if fault not in PLAN["faults"]:
        raise ValueError("Unknown intervention")
    owners = {e.eid for e in rows if e.act == m.CREATE}
    for e in rows:
        if e.act not in SCOPE:
            continue
        if fault in ("E01", "E10") and (
            e.act != m.CREATE or (e.terms if fault == "E01" else e.score) is None
        ):
            continue
        if fault in ("E03", "E04", "E08", "E09", "E12") and (
            e.act not in CHILD or e.owner not in owners
        ):
            continue
        if fault == "E12" and len(owners) < 2:
            continue
        yield e


def priority(seed, fault, mode, cid, e, n):
    # Exponential race, deterministic nested sampling without replacement.
    u = (int(key(seed, fault, mode, cid, e.eid)[:13], 16) + 1) / (2**52 + 1)
    if mode == "MCAR":
        weight = 1
    elif mode == "MAR":
        weight = 1 + min(120, n) / 20
    elif mode == "MNAR":
        condition = {
            "E01": (e.terms or 0) > 36,
            "E02": e.act in (m.CREATE, m.ACCEPT),
            "E03": int(key(e.owner)[:2], 16) < 128,
            "E07": e.time is not None
            and e.time % (24 * 3600 * 10**9) < 12 * 3600 * 10**9,
        }[fault]
        weight = 4 if condition else 1
    else:
        raise ValueError("Unknown missingness")
    return -math.log(u) / weight


def scenarios(logs, seeds=None):
    yield "clean", {}, 0, 0
    # Remains visible even when E02 deletes every eligible event.
    observed_size = {
        cid: sum(e.act not in SCOPE for e in rows) for cid, rows in logs.items()
    }
    for seed in seeds or PLAN["seeds"]:
        for fault in PLAN["faults"]:
            modes = (
                ("MCAR", "MAR", "MNAR") if fault in PLAN["missing"] else ("uniform",)
            )
            for mode in modes:
                ranked = sorted(
                    (
                        priority(
                            seed,
                            fault,
                            "MCAR" if mode == "uniform" else mode,
                            cid,
                            e,
                            observed_size[cid],
                        ),
                        cid,
                        e.pos,
                    )
                    for cid, rows in logs.items()
                    for e in eligible(rows, fault)
                )
                for rate in PLAN["levels"][1:]:
                    n = (len(ranked) * rate + 50) // 100
                    chosen = defaultdict(set)
                    for _, cid, i in ranked[:n]:
                        chosen[cid].add(i)
                    yield f"{fault}/{mode}/{rate}/{seed}", dict(chosen), len(ranked), n


def apply(rows, fault, positions):
    if not positions:
        return rows
    if not set(positions) <= {e.pos for e in eligible(rows, fault)}:
        raise ValueError("Ineligible source position")
    creates = {e.eid: e for e in rows if e.act == m.CREATE}
    result = []
    serial = max(e.pos for e in rows) + 1
    for e in rows:
        if e.pos not in positions:
            result.append(e)
            continue
        if fault == "E01":
            e = replace(e, terms=None)
        elif fault == "E02":
            continue
        elif fault == "E03":
            e = replace(e, offer=None)
        elif fault == "E04":
            e = replace(e, offer=key("invalid_link", e.eid))
        elif fault in ("E05", "E06", "E10"):
            result.append(e)
            e = replace(e, pos=serial)
            serial += 1
            if fault == "E06":
                e = replace(e, life="suspend")
            elif fault == "E10":
                e = replace(e, score=0 if e.score else 600)
        elif fault == "E07":
            e = replace(e, time=None)
        elif fault in ("E08", "E09"):
            origin = creates[e.owner]
            e = replace(e, time=origin.time - (10**9 if fault == "E09" else 0))
        elif fault == "E11":
            e = replace(e, life="schedule")
        elif fault == "E12":
            others = sorted(set(creates) - {e.owner})
            e = replace(e, offer=others[int(key(e.eid)[:8], 16) % len(others)])
        result.append(e)
    return tuple(result)
