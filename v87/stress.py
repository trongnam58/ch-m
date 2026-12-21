"""Paired replay. Generate predictions without the reference table or fault names."""

from collections import Counter, defaultdict

from v5.graph import key
from v55 import engine
from v80.core import Case
from v83 import benchmark, release
from v85 import controls

from .hypotheses import candidates
from .integrity import BINARY, WATCH, projections


def predict(rows, prior):
    if not rows:
        return {}, {}, set(), False
    case = Case(rows)
    now = projections(case)
    equal = {k for k, v in now.items() if prior[k] == v}
    return case.record["decisions"], candidates(case), equal, now == prior


def measure(logs, data):
    # An explicitly simulated, prior, same-source receipt. No labels in projections.
    snapshots = {key(cid): projections(Case(rows)) for cid, rows in logs.items()}
    views = {}
    cache = {}
    for name, chosen, _, documents in engine.scenarios(logs, "dev"):
        if documents:
            continue
        if name in views:
            raise ValueError("Duplicate scenario")
        views[name] = []
        for cid, (uid, rows) in chosen.items():
            if (cid, uid) not in cache:
                cache[cid, uid] = predict(rows, snapshots[cid])
            views[name].append((cid, uid))
    if len(views) != 226:
        raise ValueError("Incomplete dev replay")
    truth = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    if truth.keys() != snapshots.keys():
        raise ValueError("Reference mismatch")
    result = defaultdict(Counter)
    for name, selected in views.items():
        family = name.split("/")[0]
        scopes = (
            [family]
            if family == "clean"
            else [family, "common" if family in benchmark.COMMON else "extended"]
        )
        for cid, uid in selected:
            base, candidate, equal, all_match = cache[cid, uid]
            for scope in scopes:
                stats = result[scope]
                withheld = False
                for k, label in truth[cid].items():
                    if label not in BINARY:
                        continue
                    stats["scorable"] += 1
                    if k in candidate:
                        stats["hypotheses"] += 1
                        stats["hypothesis_errors"] += int(candidate[k][0] != label)
                    if base.get(k) not in BINARY:
                        continue
                    wrong = base[k] != label
                    stats["base"] += 1
                    stats["errors"] += int(wrong)
                    if wrong:
                        stats["errors_" + k] += 1
                    for prefix, keep in (
                        ("watched", k not in WATCH),
                        ("whole", all_match),
                        ("scoped", k in equal),
                    ):
                        stats[prefix + "_kept"] += int(keep)
                        stats[prefix + "_errors"] += int(keep and wrong)
                        stats[prefix + "_correct_deferred"] += int(
                            not keep and not wrong
                        )
                    withheld |= k not in equal
                stats["views_with_mismatch_deferral"] += int(withheld)
    if (
        result["clean"]["base"] != 1029
        or result["common"]["scorable"] != 106144
        or result["extended"]["errors"] != 290
    ):
        raise ValueError("Frozen development results changed")
    return {"scenarios": len(views), "unique_views": len(cache), "groups": dict(result)}
