"""Replay the v8.2 estimand. Keep case identity and scoring when no events survive."""

import json
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256

import numpy as np

from src.loan_v3 import common
from v52 import controls
from v55 import engine, faults
from v82 import benchmark as base
from v82.benchmark import ARMS, CODES, COMMON, EXTENDED


def _prediction(rows, saved, upstream):
    if not rows:
        # All methods abstain. Encoding 0 means no claim and no flag.
        return np.zeros((len(ARMS), len(CODES)), dtype=np.int8)
    return base._infer(
        rows, saved if saved is not None else base._fresh(rows, upstream())
    )


def _predict(logs, saved, selectors, split="dev"):
    empty = set()
    upstream = lru_cache(maxsize=1)(controls.github)
    cache, groups, probes = {}, {}, defaultdict(dict)
    grid = {
        f"{f}/{r}/{s}"
        for f in (*COMMON, *faults.NEW)
        for r in faults.RATES
        for s in faults.SEEDS
    } | {"clean"}
    if selectors.keys() != {
        s for s in grid if s.split("/")[0] in COMMON or s == "clean"
    }:
        raise ValueError("Invalid baseline")
    for name, chosen, _, docs in engine.scenarios(logs, split):
        if name not in grid or docs != (name.split("/")[0] in faults.DOCUMENTS):
            raise ValueError("Unexpected or duplicate scenario")
        grid.remove(name)
        if docs:
            continue
        groups[name] = base._selected(name, chosen, selectors)
        for uid, rows in chosen.values():
            if uid not in cache:
                cache[uid] = _prediction(rows, saved.get(uid), upstream)
                if not rows:
                    empty.add(uid)
    if grid or not saved.keys() <= cache.keys():
        raise ValueError("Incomplete replay")
    count = len(cache)
    for name, cid, uid, rows in base._probes(logs):
        if uid not in cache:
            cache[uid] = _prediction(rows, None, upstream)
        probes[name][cid] = uid
    if probes["paired"] != probes["reversed"]:
        raise ValueError("Probe order altered event multiset")
    return cache, groups, probes, count, empty


def _arrays(group, cache, truth):
    if not group:
        return (
            np.zeros((0, len(CODES)), dtype=np.int8),
            np.zeros((0, len(ARMS), len(CODES)), dtype=np.int8),
            (),
        )
    return base._arrays(group, cache, truth)


def _bootstrap(actual, pred, ids):
    if len(ids):
        return base._bootstrap(actual, pred, ids)
    comparisons = (
        "screen_minus_flag",
        "screen_minus_sql_object",
        "screen_minus_kg_trace",
        "kg_trace_minus_sql_object",
        "hybrid_minus_kg_trace",
        "screen_minus_github",
    )
    return {
        "applications": 0,
        "draws": 0,
        "seed": base.SEED,
        "delta_f1": {
            name: {"valid_draws": 0, "delta": None, "ci95": None}
            for name in comparisons
        },
    }


def _score(cache, groups, probes, truth):
    families = defaultdict(list)
    for name, chosen in groups.items():
        families[name.split("/")[0]].extend(chosen.items())

    def arrays(names):
        return _arrays([pair for f in names for pair in families[f]], cache, truth)

    def block(names):
        y, p, ids = arrays(names)
        return base._summary(y, p) | {
            "applications": len(set(ids)),
            "case_visits": len(ids),
        }

    y, p, ids = arrays(COMMON)
    sensitivity, intervals = {}, {"common": _bootstrap(y, p, ids)}
    for exclude, omit in (
        ((), ("R12",)),
        ((), ("R15",)),
        ((), ("R12", "R15")),
        (("F6",), ("R12",)),
        (("F6",), ("R12", "R15")),
    ):
        yy, pp, cases = arrays([f for f in COMMON if f not in exclude])
        keep = [k not in omit for k in CODES]
        tag = "without_" + "_".join((*exclude, *omit))
        sensitivity[tag] = base._summary(yy[:, keep], pp[:, :, keep])
        if exclude:
            intervals[tag] = _bootstrap(yy[:, keep], pp[:, :, keep], cases)
    ey, ep, extra_ids = arrays(EXTENDED)
    intervals["extended"] = _bootstrap(ey, ep, extra_ids)
    by_fault = {f: block([f]) for f in (*COMMON, *EXTENDED)}
    return {
        "clean": block(["clean"]),
        "common": block(COMMON),
        "extended": block(EXTENDED),
        "families": by_fault,
        "leave_one_out": {f: block([g for g in COMMON if g != f]) for f in COMMON},
        "sensitivity": sensitivity,
        "bootstrap": intervals,
        "screen_vs_flag": base._added(y, p, ids, "screen", "flag"),
        "hybrid_vs_kg": base._added(y, p, ids, "hybrid", "kg_trace"),
        "screen_vs_kg_disagreements": int(
            (
                (p[:, ARMS.index("screen")] == 1) != (p[:, ARMS.index("kg_trace")] == 1)
            ).sum()
        ),
        "probes": {
            name: base._summary(*_arrays(chosen.items(), cache, truth)[:2])
            for name, chosen in probes.items()
        },
    }


def _strata(cache, groups, truth, empty):
    strata = defaultdict(list)
    for name, chosen in groups.items():
        if name == "clean":
            continue
        family, rate, _ = name.split("/")
        scope = "common" if family in COMMON else "extended"
        strata[scope, rate].extend(chosen.items())
        strata[family, rate].extend(chosen.items())
    rates = defaultdict(dict)
    for (family, rate), group in strata.items():
        y, p, ids = _arrays(group, cache, truth)
        rates[family][rate] = base._summary(y, p) | {
            "applications": len(set(ids)),
            "visits": len(ids),
            "no_visible_events": sum(uid in empty for _, uid in group),
        }
    by_rule = {}
    for scope in ("common", "extended"):
        group = [
            pair
            for (name, _), visits in strata.items()
            if name == scope
            for pair in visits
        ]
        y, p, _ = _arrays(group, cache, truth)
        by_rule[scope] = {
            code: base._summary(y[:, i : i + 1], p[:, :, i : i + 1])
            for i, code in enumerate(CODES)
        }
    return {"rates": dict(rates), "by_rule": by_rule}


def run(logs, legacy, *, split="dev", confirmed=False):
    """Use a verified v5.3 ledger of the same split. Never load a cohort here."""
    if split not in ("dev", "heldout") or confirmed is not (split == "heldout"):
        raise ValueError("Confirmation required for reserved cohort only")
    digest, ledger_sha, saved, selectors = base._ledger(legacy, split)
    if {common.key(c) for c in logs} != selectors["clean"].keys() or (
        not confirmed and len(logs) != 125
    ):
        raise ValueError("Expected the pinned dev cohort")
    cache, groups, probes, count, empty = _predict(logs, saved, selectors, split)
    # Re-open verified bytes *after* prediction. No labels are inputs to channels.
    raw = (legacy / "ledger.jsonl").read_bytes()
    if sha256(raw).hexdigest() != ledger_sha:
        raise ValueError("Baseline changed during inference")
    ref = next(
        r["reference"]
        for r in map(json.loads, raw.splitlines())
        if r.get("scenario") == "clean"
    )
    if ref.keys() != groups["clean"].keys():
        raise ValueError("Reference cohort mismatch")
    truth = {cid: base._encoded(row) for cid, row in ref.items()}
    result = {
        "audit": {
            "split": split,
            "baseline_manifest": digest,
            "ledger": ledger_sha,
            "technical_reference_only": True,
            "hybrid_exploratory": True,
            "common_scenarios": 135,
            "extended_scenarios": 90,
            "unique_log_views": count,
            "additional_probe_views": len(cache) - count,
            "frozen_control_views": len(saved),
        },
        **_score(cache, groups, probes, truth),
    }

    result["strata"] = _strata(cache, groups, truth, empty)
    available = []
    for family in COMMON:
        methods = result["families"][family]["methods"]
        a, b = (methods[name]["f1"] for name in ("screen", "flag"))
        if a is not None and b is not None:
            available.append(a - b)
    result["strata"]["unweighted_common"] = {
        "defined_families": len(available),
        "mean_delta_f1": sum(available) / len(available) if available else None,
    }
    result["strata"]["no_visible_events"] = len(empty)
    return result
