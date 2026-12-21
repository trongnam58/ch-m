"""Read-only audit of the v8.7 dev measurement. No new split, prediction or receipt."""

import json
from collections import Counter, defaultdict

from v5.graph import key
from v55 import engine
from v80.core import Case
from v83 import benchmark, release
from v85 import baseline, controls
from v87 import __main__ as app
from v87 import stress
from v87.integrity import BINARY, projections


def replay(logs, data, metrics):
    # Review what was excluded from the headline measures. Never give labels to predict.
    snapshots = {key(cid): projections(Case(rows)) for cid, rows in logs.items()}
    views = []
    cache = {}
    for name, chosen, _, documents in engine.scenarios(logs, "dev"):
        if documents:
            continue
        family = name.split("/")[0]
        group = (
            "clean"
            if family == "clean"
            else ("common" if family in benchmark.COMMON else "extended")
        )
        for cid, (uid, rows) in chosen.items():
            if (cid, uid) not in cache:
                cache[cid, uid] = stress.predict(rows, snapshots[cid])
            views.append((group, family, cid, uid))
    gold = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    groups = defaultdict(Counter)
    cases = defaultdict(set)
    distinct = defaultdict(set)
    for group, family, cid, uid in views:
        pred, _, equal, _ = cache[cid, uid]
        stats = groups[group]
        stats["views"] += 1
        if not pred:
            stats["empty"] += 1
        stats["mismatch_candidates"] += len(set(pred) - equal)
        stats["views_with_any_mismatch"] += int(bool(set(pred) - equal))
        for rule, y in gold[cid].items():
            actual = pred.get(rule)
            if y in BINARY and actual == "INACTIVE":
                stats["active_now_inactive"] += 1
                stats["inactive_matching"] += int(rule in equal)
            if actual not in BINARY:
                continue
            if y not in BINARY:
                stats["unscored_binary_" + y] += 1
                stats["unscored_kept_" + y] += int(rule in equal)
                continue
            stats["base"] += 1
            stats["scoped_kept"] += int(rule in equal)
            if actual != y:
                stats["errors"] += 1
                stats["wrong_" + actual] += 1
                stats["scoped_errors"] += int(rule in equal)
                cases[group].add(cid)
                distinct[group].add((cid, rule))
                distinct["views_" + group].add((cid, uid, rule))
                cases[family].add(cid)
    for group, stats in groups.items():
        saved = metrics["replay"]["groups"][group]
        for k in ("base", "scoped_kept", "errors", "scoped_errors"):
            if stats[k] != saved[k]:
                raise ValueError(f"dev replay disagreement on {group} {k}")
        stats.update(
            distinct_wrong_cases=len(cases[group]),
            distinct_wrong_pairs=len(distinct[group]),
            distinct_wrong_view_pairs=len(distinct["views_" + group]),
        )
    return {
        "groups": dict(groups),
        "affected_cases": {k: len(v) for k, v in cases.items()},
        "cached": len(cache),
    }


if __name__ == "__main__":
    logs, data = baseline.inputs()
    stamp, _ = app.inputs_stamp(data)
    metrics = app.verify(app.folder(stamp), stamp)
    print(json.dumps(replay(logs, data, metrics), indent=2, sort_keys=True))
