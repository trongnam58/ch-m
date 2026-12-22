"""Evaluation of v8.8 against frozen baselines on one cohort.

Inputs: a cohort with its verified v8.3 data (dev: v85.baseline.inputs; D4: the single
owner run, see heldout.py), saved baseline predictions from the verified v5.3 ledger of
the same split (v82.benchmark._ledger) and its clean reference
(v85.controls.references). Reference labels are read for scoring only, after every
prediction exists. The reference is the closed-world verdict on the clean log, a
technical target, not a legal finding. Dev cross-fits invariants over five case folds;
any other cohort uses the model mined on all dev cases.
"""

import hashlib
import random
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from v5.graph import ACT, LIFE
from v52 import controls as sqlc
from v55 import engine
from v80.core import Case
from v82 import benchmark as frozen
from v82.benchmark import COMMON
from v83 import release
from v85 import baseline
from v85 import controls as reference
from v401 import CODES

from . import applicability, assumptions, checks, invariants, protocol, semantics, tiers
from .assumptions import ALL, BINARY, NO, OFF, UNK, activities, kind, subject
from .ledger import CONFIRMED, OPEN, Ledger, Record

FOLDS = 5
SEED = 880
DRAWS = 2000
SCENARIOS = 226
BASELINES = ("github", "sql_object", "kg_trace", "sql_checked", "v87")
# Same evidence, one component removed or replaced.
ABLATIONS = ("abl_footprint", "abl_checks_only", "abl_no_proven")
OURS = ("v88_proven", "v88_checked", "v88")
METHODS = BASELINES + ABLATIONS + OURS
ADMIT = {
    "v88_proven": frozenset({tiers.PROVEN}),
    "v88_checked": frozenset({tiers.PROVEN, tiers.CHECKED}),
    "v88": tiers.CONCLUDING,
}
COMPARE = (
    ("v88", "sql_checked"),
    ("v88", "kg_trace"),
    ("v88", "sql_object"),
    ("v88", "abl_footprint"),
    ("v88", "abl_checks_only"),
    ("v88", "abl_no_proven"),
    ("v88", "v87"),
)
DEV_CASES = 125
BATCH = 1024
# Deletion-only families: a sound decision may only move toward UNKNOWN there.
DELETION = ("F1", "F3", "F4", "F5", "F7", "F15")
# Frozen numbers of earlier releases on the same grid. A mismatch means changed inputs.
FROZEN = {
    ("common", "sql_object"): (106144, 71192, 5635),
    ("common", "kg_trace"): (106144, 60160, 3270),
}
AUDIENCE = {
    "complete": "data owner",
    "timed": "data owner",
    "unique": "data owner",
    "linked": "data owner",
    "valued": "data owner",
    "semantics": "domain expert",
    "applies": "legal expert",
}


def fold(cid):
    return int(hashlib.sha256(cid.encode()).hexdigest(), 16) % FOLDS


def scopes(name):
    family = name.split("/")[0]
    if family == "clean":
        return ("clean",)
    return (family, "common" if family in COMMON else "extended")


def collect(logs, split="dev"):
    views, groups, clean = {}, {}, {}
    for name, chosen, _, documents in engine.scenarios(logs, split):
        if documents:
            continue
        if name in groups:
            raise ValueError("Duplicate scenario")
        groups[name] = []
        for cid, (uid, rows) in chosen.items():
            if views.setdefault(uid, (cid, rows))[0] != cid:
                raise ValueError("A view belongs to two cases")
            groups[name].append((cid, uid))
            if name == "clean":
                clean[cid] = rows
    if len(groups) != SCENARIOS or len(clean) != len(logs) or not clean:
        raise ValueError("Incomplete scenario grid")
    if split == "dev" and len(clean) != DEV_CASES:
        raise ValueError("Dev cohort changed")
    return views, groups, clean


def _decisions(rows):
    return Case(rows).record["decisions"] if rows else {}


def decide(views, workers, batch=BATCH):
    """Batches bound the pickled copies in flight; D4 has about four times dev's views."""
    uids = sorted(views)
    if workers <= 1:
        return {u: _decisions(views[u][1]) for u in uids}
    out = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i in range(0, len(uids), batch):
            part = uids[i : i + batch]
            rows = [views[u][1] for u in part]
            out.update(zip(part, pool.map(_decisions, rows, chunksize=32), strict=True))
    return out


def controls(views, saved):
    upstream = None
    out = {}
    for uid, (_, rows) in views.items():
        if uid in saved:
            out[uid] = saved[uid]
        elif rows:
            upstream = upstream or sqlc.github()
            out[uid] = frozen._fresh(rows, upstream)
        else:
            out[uid] = {m: dict.fromkeys(CODES, OFF) for m in frozen.BASE}
    return out


def models(clean):
    profiles = {cid: invariants.profile(rows) for cid, rows in clean.items()}
    cross = {
        f: invariants.mine(p for c, p in profiles.items() if fold(c) != f)
        for f in range(FOLDS)
    }
    return cross, invariants.mine(profiles.values())


def assess(rows, saved, decisions, model):
    sql = saved["sql_object"]
    refuted_i, tested_i = checks.integrity(rows)
    prof = invariants.profile(rows)
    refuted_m, tested_m, fired = invariants.assess(model, prof)
    refuted = refuted_i | refuted_m
    complete = frozenset(
        r[ACT] for r in rows if str(r.get(LIFE) or "").lower() == "complete"
    )
    evidence = tiers.Evidence(
        prof.acts, complete, refuted, (tested_i | tested_m) - refuted
    )
    found = {k: semantics.patterns(k, sql[k], rows) for k in CODES}
    verdicts = {
        k: tiers.classify(k, sql[k], decisions.get(k), evidence, found[k])
        for k in CODES
    }
    preds = {
        "github": saved["github"],
        "sql_object": sql,
        "kg_trace": saved["kg_trace"],
        "sql_checked": checks.sql_checked(sql, rows),
        "v87": {k: decisions.get(k, UNK) for k in CODES},
        "abl_footprint": footprint_guard(sql, refuted),
    }
    only_checks = tiers.Evidence(prof.acts, complete, refuted_i, tested_i - refuted_i)
    for name, proof, ev in (
        ("abl_checks_only", decisions, only_checks),
        ("abl_no_proven", {}, evidence),
    ):
        alt = {
            k: tiers.classify(k, sql[k], proof.get(k), ev, found[k]) for k in CODES
        }
        preds[name] = tiers.conclusions(alt, tiers.CONCLUDING)
    for name, admitted in ADMIT.items():
        preds[name] = tiers.conclusions(verdicts, admitted)
    return preds, verdicts, fired


def _touches(a, names):
    s = subject(a)
    return s == ALL or s in names or s.split(".")[0] in names


def footprint_guard(sql, refuted):
    """Ablation: withhold when any refuted atom touches the rule, whatever the verdict."""
    out = {}
    for k, v in sql.items():
        names = activities(k) | {
            assumptions.ACTIVATION_FIELD.get(k),
            assumptions.EXISTENCE_FIELD.get(k),
        }
        hit = v in BINARY and any(_touches(a, names) for a in refuted)
        out[k] = UNK if hit else v
    return out


def predict(views, saved, cross, workers):
    decisions = decide(views, workers)
    baselines = controls(views, saved)
    return {
        uid: assess(rows, baselines[uid], decisions[uid], cross[fold(cid)])
        for uid, (cid, rows) in views.items()
    }


def _rate(a, b):
    return a / b if b else None


def _summary(st):
    return {
        "pairs": st["n"],
        "concluded": st["concluded"],
        "wrong": st["wrong"],
        "coverage": _rate(st["concluded"], st["n"]),
        "risk": _rate(st["wrong"], st["concluded"]),
        "violations_claimed": st["claimed"],
        "violations_correct": st["claimed_correct"],
        "violation_precision": _rate(st["claimed_correct"], st["claimed"]),
        "violation_recall": _rate(st["claimed_correct"], st["gold_violations"]),
    }


def tally(groups, results, gold):
    stats = defaultdict(Counter)
    tier_stats = defaultdict(Counter)
    depth = defaultdict(Counter)
    per_case = defaultdict(lambda: defaultdict(lambda: np.zeros((len(METHODS), 3))))
    for name, pairs in groups.items():
        where = scopes(name)
        for cid, uid in pairs:
            preds, verdicts, _ = results[uid]
            for k, y in gold[cid].items():
                if y not in BINARY:
                    continue
                v, sql = verdicts[k], preds["sql_object"][k]
                for s in where:
                    t = tier_stats[s, v.tier]
                    t["pairs"] += 1
                    if v.verdict in BINARY:
                        t["binary"] += 1
                        t["wrong"] += v.verdict != y
                    if v.tier == tiers.REFUTED and sql in BINARY:
                        tier_stats[s, "sql_refuted"]["wrong" if sql != y else "right"] += 1
                    if v.tier in (tiers.CHECKED, tiers.UNCHECKED) and v.verdict in BINARY:
                        d = depth[s, len(v.open)]
                        d["concluded"] += 1
                        d["wrong"] += v.verdict != y
                    if v.tier == tiers.PROVEN and v.verdict in BINARY:
                        depth[s, -1]["concluded"] += 1
                        depth[s, -1]["wrong"] += v.verdict != y
                    depth[s, "pairs"]["n"] += 1
                    row = per_case[s][cid]
                    for i, m in enumerate(METHODS):
                        p = preds[m].get(k, UNK)
                        st = stats[s, m]
                        st["n"] += 1
                        st["gold_violations"] += y == NO
                        row[i, 0] += 1
                        if p in BINARY:
                            st["concluded"] += 1
                            st["wrong"] += p != y
                            st["claimed"] += p == NO
                            st["claimed_correct"] += p == NO and y == NO
                            row[i, 1] += 1
                            row[i, 2] += p != y
    return stats, tier_stats, depth, per_case


def _interval(values):
    values = values[~np.isnan(values)]
    if not len(values):
        return None
    lo, hi = np.percentile(values, [2.5, 97.5])
    return [float(lo), float(hi)]


def bootstrap(per_case, draws=DRAWS, seed=SEED):
    rng = np.random.default_rng(seed)
    out = {}
    for s in ("clean", "common", "extended"):
        cases = per_case[s]
        ids = sorted(cases)
        arr = np.stack([cases[c] for c in ids])
        sums = arr[rng.integers(0, len(ids), size=(draws, len(ids)))].sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            coverage = sums[..., 1] / sums[..., 0]
            risk = sums[..., 2] / sums[..., 1]
        out[s] = {"cases": len(ids), "draws": draws, "seed": seed}
        for a, b in COMPARE:
            i, j = METHODS.index(a), METHODS.index(b)
            out[s][f"{a} - {b}"] = {
                "risk": _interval(risk[:, i] - risk[:, j]),
                "coverage": _interval(coverage[:, i] - coverage[:, j]),
            }
    return out


def curve(depth, scope_name):
    """Admit PROVEN, then conditional verdicts with at most j open atoms."""
    n = depth[scope_name, "pairs"]["n"]
    levels = sorted(j for s, j in depth if s == scope_name and isinstance(j, int) and j >= 0)
    c = depth[scope_name, -1]["concluded"]
    w = depth[scope_name, -1]["wrong"]
    points = [{"max_open": None, "coverage": _rate(c, n), "risk": _rate(w, c)}]
    for j in levels:
        c += depth[scope_name, j]["concluded"]
        w += depth[scope_name, j]["wrong"]
        points.append({"max_open": j, "coverage": _rate(c, n), "risk": _rate(w, c)})
    return points


def clean_ledger(groups, results, clean, gold):
    """Records for clean conclusions: open process atoms plus open legal atoms."""
    records, legal = [], Counter()
    for cid, uid in groups["clean"]:
        resolved = applicability.resolve(clean[cid])
        _, verdicts, _ = results[uid]
        for k, v in sorted(verdicts.items()):
            status, atoms = applicability.applicability(k, resolved)
            legal[status] += 1
            if v.tier in tiers.CONCLUDING:
                records.append(Record(cid, k, v.verdict, v.open | atoms))
    ledger = Ledger(records)
    violations = [r for r in records if r.verdict == NO]
    explained = Counter(
        a for r in violations for a in r.atoms if kind(a) == "semantics"
    )
    queue = ledger.queue({})
    return ledger, {
        "records": len(records),
        "violations": len(violations),
        "gold_violations": sum(y == NO for row in gold.values() for y in row.values()),
        "pattern_violations": dict(explained),
        "violations_with_pattern": sum(
            any(kind(a) == "semantics" for a in r.atoms) for r in violations
        ),
        "applicability": dict(legal),
        "queue": [
            {
                "atom": a,
                "audience": AUDIENCE[kind(a)],
                "records": n,
                "violations": sum(a in r.atoms for r in violations),
            }
            for a, n in queue
        ],
    }


def recomputation(ledger, steps=400, seed=SEED):
    """Incremental update must equal full recomputation; count records touched."""
    atoms = sorted({a for r in ledger.records for a in r.atoms})
    base = ledger.recompute({})
    single = []
    for a in atoms:
        for value in (True, False):
            new = {a: value}
            got, touched = ledger.update(base, {}, new)
            if got != ledger.recompute(new):
                raise AssertionError("Incremental update disagrees for " + a)
            single.append(len(touched))
    rng = random.Random(seed)
    beliefs, statuses, touched_total = {}, base, 0
    for _ in range(steps):
        a = rng.choice(atoms)
        new = dict(beliefs)
        value = rng.choice((True, False, None))
        if value is None:
            new.pop(a, None)
        else:
            new[a] = value
        statuses, touched = ledger.update(statuses, beliefs, new)
        touched_total += len(touched)
        beliefs = new
        if statuses != ledger.recompute(beliefs):
            raise AssertionError("Incremental sequence disagrees with recomputation")
    total = len(ledger.records)
    return {
        "records": total,
        "atoms": len(atoms),
        "single_change_mean_touched": float(np.mean(single)) if single else 0.0,
        "single_change_max_touched": max(single, default=0),
        "single_change_mean_share": float(np.mean(single)) / total if total else None,
        "sequence_steps": steps,
        "sequence_touched": touched_total,
        "sequence_full_cost": steps * total,
        "sequence_equal": True,
        "confirmed_after_sequence": sum(s == CONFIRMED for s in statuses),
        "open_after_sequence": sum(s == OPEN for s in statuses),
    }


def frozen_check(stats):
    out = {}
    for (s, m), expected in FROZEN.items():
        st = stats[s, m]
        got = (st["n"], st["concluded"], st["wrong"])
        if got != expected:
            raise ValueError(f"Frozen baseline changed for {m} on {s}: {got}")
        out[f"{s}/{m}"] = list(got)
    return out


def dev_model():
    """Invariants mined on all 125 dev cases: the only model applied outside dev."""
    logs, _ = baseline.inputs()
    _, _, clean = collect(logs, "dev")
    return models(clean)[1]


def run(workers=8):
    logs, data = baseline.inputs()
    return score(logs, data, "dev", workers)


def score(logs, data, split, workers, model=None, mode=None):
    """Dev without a model cross-fits invariants; otherwise one dev model for every case.

    `data` is v8.3's verified output for the split. On D4 it may be None when v8.3 failed
    after the load; the published v5.3 ledger then serves alone and the audit says so.
    """
    if split not in ("dev", "heldout") or (split == "dev" and data is None):
        raise ValueError("Unknown cohort or missing verified dev outputs")
    if data is not None and data.get("split") != split:
        raise ValueError("Cohort and verified data disagree")
    if split == "heldout" and model is None:
        raise ValueError("D4 needs the model mined on dev")
    legacy = release._paths(split)[1]
    digest, ledger_sha, saved, _ = frozen._ledger(legacy, split)
    if data is not None and data["stress"]["audit"]["ledger"] != ledger_sha:
        raise ValueError("v8.3 scored another ledger")
    views, groups, clean = collect(logs, split)
    if model is None:
        cross, full = models(clean)
        mined = {"full": full.sizes(), "folds": {f: m.sizes() for f, m in cross.items()}}
    else:
        cross = dict.fromkeys(range(FOLDS), model)
        mined = {"full": model.sizes(), "folds": {}}
    results = predict(views, saved, cross, workers)
    unique_views, fresh_views = len(views), sum(u not in saved for u in views)
    del views  # the perturbed logs are the largest object; scoring needs only results
    # Labels enter only now.
    gold = reference.references(legacy, ledger_sha)
    if gold.keys() != clean.keys():
        raise ValueError("Reference cohort mismatch")
    stats, tier_stats, depth, per_case = tally(groups, results, gold)
    reproduced = frozen_check(stats) if split == "dev" else None
    ledger, decisions = clean_ledger(groups, results, clean, gold)
    names = sorted({s for s, _ in stats}, key=lambda s: (len(s) > 8, s))
    fired = Counter(f[0] for _, verdicts, fs in results.values() for f in fs)
    metrics = {
        "audit": {
            "split": split,
            "mode": mode or ("dev" if model is None else split),
            "cases": len(clean),
            "invariants_from": "dev, 5 case folds" if model is None else "all dev cases",
            "baseline_manifest": digest,
            "ledger": ledger_sha,
            "scenarios": len(groups),
            "unique_views": unique_views,
            "fresh_views": fresh_views,
            "folds": FOLDS if model is None else 0,
            "reproduced": reproduced,
            "v83_verified": data is not None,
            "technical_reference_only": True,
        },
        "methods": {
            s: {m: _summary(stats[s, m]) for m in METHODS} for s in names
        },
        "tiers": {
            s: {
                t: dict(tier_stats[s, t])
                for t in (*tiers.TIERS, "sql_refuted")
                if tier_stats[s, t]
            }
            for s in names
        },
        "curves": {s: curve(depth, s) for s in ("clean", "common", "extended")},
        "bootstrap": bootstrap(per_case),
        "monotonicity": {
            f: {
                "proven": tier_stats[f, tiers.PROVEN]["binary"],
                "proven_wrong": tier_stats[f, tiers.PROVEN]["wrong"],
            }
            for f in DELETION
        },
        "invariants": mined | {"fired": dict(fired)},
        "decisions": decisions,
        "recomputation": recomputation(ledger),
        "legal": {
            "rules": applicability.table(),
            "provisions": [
                {"node": p.node, "atom": p.atom, "kind": p.kind, "reading": p.reading}
                for p in applicability.PROVISIONS
            ],
            "resolved": _resolved(clean),
        },
        "hypotheses": semantics.hypotheses(clean),
    }
    metrics["preregistered"] = {"fixed": protocol.FIXED, "checks": protocol.judge(metrics)}
    return metrics


def _resolved(clean):
    out = defaultdict(Counter)
    for rows in clean.values():
        res = applicability.resolve(rows)
        for p in applicability.PROVISIONS:
            out[p.atom][{True: "true", False: "false"}.get(res.get(p.atom), "open")] += 1
    return {a: dict(c) for a, c in out.items()}
