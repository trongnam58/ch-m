"""Paired benchmark. The reserved split is gated separately by the release runner."""

import json
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256

import numpy as np

from src.loan_v3 import common
from v40.provenance import trace
from v52 import controls
from v52.controls import NO, OFF, UNK, YES, visible
from v54.engine import manifest
from v55 import engine, faults, policy
from v401 import CODES
from v401.benchmark import candidates

BASE = ("kg_trace", "sql_object", "github")
ARMS = ("flag", "screen", *BASE, "hybrid", "decision")
DECISIVE = {*BASE, "decision"}
LABEL = {YES: -1, NO: 1, OFF: 0, UNK: 0, "CONFLICT": 0}
COMMON = tuple(f"F{i}" for i in range(1, 10))
EXTENDED = tuple(f for f in faults.NEW if f not in faults.DOCUMENTS)
DRAWS, SEED = 3000, 601


def _encoded(values):
    if set(values) != set(CODES) or not set(values.values()) <= LABEL.keys():
        raise ValueError("Invalid rule set or state")
    return [LABEL[values[k]] for k in CODES]


def _ledger(folder, split="dev"):
    """Pin the exact snapshot. Return only predictions and opaque view selectors."""
    digest, meta = manifest(folder, split)
    raw = (folder / "ledger.jsonl").read_bytes()
    if sha256(raw).hexdigest() != meta["files"]["ledger.jsonl"]:
        raise ValueError("Ledger changed after verification")
    saved, selectors = {}, {}
    for row in map(json.loads, raw.splitlines()):
        if "view" in row:
            uid = row["view"]
            if uid in saved:
                raise ValueError("Duplicate prediction")
            saved[uid] = {m: row["predictions"][m] for m in BASE}
        else:
            name = row["scenario"]
            selected = dict(row["selected"])
            if name in selectors or len(selected) != len(row["selected"]):
                raise ValueError("Duplicate selection")
            selectors[name] = selected
    if len(saved) != meta["unique_views"] or len(selectors) != 136:
        raise ValueError("Incomplete reference grid")
    return digest, meta["files"]["ledger.jsonl"], saved, selectors


def _fresh(rows, upstream):
    result = controls.kg(rows, False)
    return {
        "kg_trace": {k: result["rules"][k]["status"] for k in CODES}
        if result
        else dict.fromkeys(CODES, OFF),
        "sql_object": controls.sql(rows, True),
        "github": upstream(rows),
    }


def _infer(rows, predictors):
    """Only visible events and the three control outputs enter this function."""
    from .workflow import channels

    if set(predictors) != set(BASE) or any("_position" in r for r in rows):
        raise ValueError("Invalid inference inputs")
    data = {m: _encoded(predictors[m]) for m in BASE}
    record = policy.assess(rows)
    data["decision"] = _encoded(record["decisions"])
    kg = predictors["kg_trace"]
    answer = channels(record, kg)
    if set(answer) != set(CODES):
        raise ValueError("Partial screening output")
    for k, item in answer.items():
        if item["decision"] != record["decisions"][k] or any(
            type(item[m]) is not bool for m in ("flag", "screen", "reconcile")
        ):
            raise ValueError("Invalid screening fields or decision drift")
    for m in ("flag", "screen"):
        data[m] = [int(answer[k][m] or answer[k]["decision"] == NO) for k in CODES]
    data["hybrid"] = [
        int(kg[k] == NO or (kg[k] == "CONFLICT" and predictors["sql_object"][k] == NO))
        for k in CODES
    ]
    return np.asarray([data[m] for m in ARMS], dtype=np.int8)


def _twins(rows, pos):
    """Adversarial controls for duplicate lifecycle conflicts. No mutation in place."""
    original = rows[pos]
    life = (
        "suspend"
        if original["lifecycle:transition"].lower() == "complete"
        else "complete"
    )
    flipped = original | {"lifecycle:transition": life}
    new_id = "Event_" + str(int(common.key(original["EventID"], pos)[:16], 16))
    if any(r["EventID"] == new_id for r in rows):
        raise ValueError("Probe ID collision")
    for name, changes in (
        ("paired", [original, flipped]),
        ("reversed", [flipped, original]),
        ("replacement", [flipped]),
        ("different_id", [original, flipped | {"EventID": new_id}]),
    ):
        yield name, visible(rows[:pos] + changes + rows[pos + 1 :])


def _probes(logs):
    for cid, rows in logs.items():
        eligible = {i for i, _ in candidates(rows, "F6")}
        if not eligible:
            continue
        pos = min(
            (i for i, r in enumerate(rows) if r["_position"] in eligible),
            key=lambda i: common.key(SEED, cid, rows[i]["EventID"]),
        )
        for name, data in _twins(rows, pos):
            yield name, common.key(cid), common.key(cid, trace(data)), data


def _selected(name, chosen, selectors):
    selected = {cid: uid for cid, (uid, _) in chosen.items()}
    if name in selectors and selectors[name] != selected:
        raise ValueError("Changed cohort or view in " + name)
    return selected


def _predict(logs, saved, selectors, split="dev"):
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
        raise ValueError("Invalid dev baseline")
    for name, chosen, _, docs in engine.scenarios(logs, split):
        if name not in grid or docs != (name.split("/")[0] in faults.DOCUMENTS):
            raise ValueError("Unexpected or duplicate scenario")
        grid.remove(name)
        if docs:
            continue
        groups[name] = _selected(name, chosen, selectors)
        for uid, rows in chosen.values():
            if uid not in cache:
                predictions = saved[uid] if uid in saved else _fresh(rows, upstream())
                cache[uid] = _infer(rows, predictions)
    if grid or not saved.keys() <= cache.keys():
        raise ValueError("Incomplete replay")
    count = len(cache)
    for name, cid, uid, rows in _probes(logs):
        if uid not in cache:
            cache[uid] = _infer(rows, _fresh(rows, upstream()))
        probes[name][cid] = uid
    if probes["paired"] != probes["reversed"]:
        raise ValueError("Probe order altered event multiset")
    return cache, groups, probes, count


def _rate(a, b):
    return a / b if b else None


def _summary(actual, pred):
    """Arrays are application-occurrences x rules and occurrences x methods x rules."""
    valid = actual != 0
    n = int(valid.sum())
    positives = int((actual == 1).sum())
    stats = {}
    for m, output in zip(ARMS, pred.transpose(1, 0, 2), strict=True):
        flags = output == 1
        tp = int((flags & (actual == 1)).sum())
        fp = int((flags & (actual == -1)).sum())
        row = stats[m] = {
            "tp": tp,
            "fp": fp,
            "fn": positives - tp,
            "unscored_flags": int((flags & ~valid).sum()),
            "precision": _rate(tp, tp + fp),
            "recall": _rate(tp, positives),
            "f1": _rate(2 * tp, positives + tp + fp),
        }
        if m in DECISIVE:
            claims = output != 0
            d = int((claims & valid).sum())
            misses = int(((output == -1) & (actual == 1)).sum())
            row.update(
                decisions=d,
                coverage=_rate(d, n),
                false_compliance=misses,
                unscored_claims=int((claims & ~valid).sum()),
                wrong=misses + fp,
                selective_error=_rate(misses + fp, d),
            )
    return {
        "pairs": int(actual.size),
        "determinate": n,
        "unscored": int(actual.size) - n,
        "positives": positives,
        "methods": stats,
    }


def _bootstrap(actual, pred, ids):
    """Resample applications jointly, retaining all rules, seeds and repeated views."""
    cases, ix = np.unique(ids, return_inverse=True)
    n = len(cases)
    if not n:
        raise ValueError("Cannot resample an empty cohort")
    flags = pred == 1
    hits = (flags & (actual[:, None] == 1)).sum(axis=2)
    denom = (flags & (actual[:, None] != 0)).sum(axis=2) + (actual == 1).sum(axis=1)[
        :, None
    ]
    grouped = np.zeros((n, len(ARMS), 2), dtype=np.int64)
    np.add.at(grouped, ix, np.stack((2 * hits, denom), axis=-1))
    draws = np.random.default_rng(SEED).integers(n, size=(DRAWS, n))
    sampled = grouped[draws].sum(axis=1)
    totals = grouped.sum(axis=0)
    comparisons = {}
    for a, b in (
        ("screen", "flag"),
        ("screen", "sql_object"),
        ("screen", "kg_trace"),
        ("kg_trace", "sql_object"),
        ("hybrid", "kg_trace"),
        ("screen", "github"),
    ):
        i, j = ARMS.index(a), ARMS.index(b)
        valid = (sampled[:, i, 1] > 0) & (sampled[:, j, 1] > 0)

        def difference(v, i=i, j=j):
            return v[..., i, 0] / v[..., i, 1] - v[..., j, 0] / v[..., j, 1]

        comparisons[f"{a}_minus_{b}"] = {
            "valid_draws": int(valid.sum()),
            "delta": float(difference(totals))
            if totals[i, 1] and totals[j, 1]
            else None,
            "ci95": np.quantile(difference(sampled[valid]), [0.025, 0.975]).tolist()
            if valid.any()
            else None,
        }
    return {"applications": n, "draws": DRAWS, "seed": SEED, "delta_f1": comparisons}


def _arrays(group, cache, truth):
    ids, views = zip(*group, strict=True)
    return (
        np.asarray([truth[c] for c in ids]),
        np.asarray([cache[u] for u in views]),
        ids,
    )


def _added(y, p, ids, new, old):
    extra = (p[:, ARMS.index(new)] == 1) & (p[:, ARMS.index(old)] != 1)
    cases = {cid for cid, row in zip(ids, extra, strict=True) if row.any()}
    pairs = {
        (cid, int(k))
        for cid, row in zip(ids, extra, strict=True)
        for k in np.flatnonzero(row)
    }
    return {
        "distinct_applications": len(cases),
        "distinct_application_rules": len(pairs),
        "by_rule": {
            k: {
                "tp": int((extra[:, i] & (y[:, i] == 1)).sum()),
                "fp": int((extra[:, i] & (y[:, i] == -1)).sum()),
                "unscored": int((extra[:, i] & (y[:, i] == 0)).sum()),
            }
            for i, k in enumerate(CODES)
            if extra[:, i].any()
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
        return _summary(y, p) | {"applications": len(set(ids)), "case_visits": len(ids)}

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
        sensitivity[tag] = _summary(yy[:, keep], pp[:, :, keep])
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
        "screen_vs_flag": _added(y, p, ids, "screen", "flag"),
        "hybrid_vs_kg": _added(y, p, ids, "hybrid", "kg_trace"),
        "screen_vs_kg_disagreements": int(
            (
                (p[:, ARMS.index("screen")] == 1) != (p[:, ARMS.index("kg_trace")] == 1)
            ).sum()
        ),
        "probes": {
            name: _summary(*_arrays(chosen.items(), cache, truth)[:2])
            for name, chosen in probes.items()
        },
    }


def run(logs, legacy, *, split="dev", confirmed=False):
    """Use a verified v5.3 ledger of the same split. Never load a cohort here."""
    if split not in ("dev", "heldout") or confirmed is not (split == "heldout"):
        raise ValueError("Confirmation required for reserved cohort only")
    digest, ledger_sha, saved, selectors = (
        _ledger(legacy, split) if confirmed else _ledger(legacy)
    )
    if {common.key(c) for c in logs} != selectors["clean"].keys() or (
        not confirmed and len(logs) != 125
    ):
        raise ValueError("Expected the pinned dev cohort")
    cache, groups, probes, count = _predict(logs, saved, selectors, split)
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
    truth = {cid: _encoded(row) for cid, row in ref.items()}
    return {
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
