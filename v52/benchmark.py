"""Paired perturbations. Only the scorer sees original outcomes or sampling keys."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from functools import lru_cache
from itertools import islice

import numpy as np

from src.loan_v3 import common as c
from v5.graph import encode
from v40.provenance import trace
from v401 import CODES, CONFIRM, PLAN
from v401 import benchmark as prior
from v401.metrics import CLAIMS

from .controls import ARMS, NO, OFF, YES, github, infer, visible

RATIOS = {
    "coverage": ("decisions", "determinate"),
    "inconsistency": ("wrong", "decisions"),
    "silent_miss_rate": ("silent_misses", "negative_reference"),
    "inactive_miss_rate": ("inactive_misses", "negative_reference"),
    "false_alarm_rate": ("false_alarms", "positive_reference"),
    "withheld_rate": ("withheld", "determinate"),
    "correct_yield": ("correct", "determinate"),
    "lost_decision_rate": ("lost_correct", "clean_correct"),
}
PRIMARY = "kg_neuro_symbolic"


def measure(gold, output, clean=None):
    d = Counter()
    for k, y in gold.items():
        p = output[k]
        if y not in CLAIMS:
            d["inactive" if y == OFF else "unresolved"] += 1
            d["unscored_claims"] += p in CLAIMS
            continue
        claim = p in CLAIMS
        d["determinate"] += 1
        d["decisions"] += claim
        d["wrong"] += claim and p != y
        d["correct"] += p == y
        d["withheld"] += not claim
        d["conflict"] += p == "CONFLICT"
        d["lost_activation"] += p == OFF
        if clean is not None and clean[k] == y:
            d["clean_correct"] += 1
            d["lost_correct"] += not claim
        if k in CONFIRM:
            continue
        if y == NO:
            d["negative_reference"] += 1
            d["detected"] += p == NO
            d["silent_misses"] += p == YES
            d["inactive_misses"] += p == OFF
        else:
            d["positive_reference"] += 1
            d["false_alarms"] += p == NO
    return d


def summary(d):
    out = {
        k: d[k]
        for k in [
            "inactive",
            "unresolved",
            "unscored_claims",
            "detected",
            "conflict",
            "lost_activation",
            *(x for pair in RATIOS.values() for x in pair),
        ]
    }
    for name, (num, den) in RATIOS.items():
        out[name] = d[num] / d[den] if d[den] else None
    return out


def interval(rows, other=None):
    """Sample application clusters, with the same weights for both arms."""
    n = len(rows)
    if other is not None and n != len(other):
        raise ValueError("Unpaired samples")
    cfg = PLAN["bootstrap"]
    weights = (
        np.random.default_rng(cfg["seed"]).multinomial(
            n, [1 / n] * n, size=cfg["draws"]
        )
        if n
        else None
    )
    result = {}

    def draws(sample, num, den):
        if not n:
            return np.array([])
        sums = weights @ np.array([(x[num], x[den]) for x in sample], dtype=np.int64)
        with np.errstate(invalid="ignore", divide="ignore"):
            return sums[:, 0] / sums[:, 1]

    for name, (num, den) in RATIOS.items():
        delta = draws(rows, num, den)
        if other is not None:
            delta -= draws(other, num, den)
        valid = delta[np.isfinite(delta)]
        result[name] = {
            "valid": len(valid),
            "percentile_95": np.quantile(valid, [0.025, 0.975]).tolist()
            if n > 1 and len(valid)
            else None,
        }
    return result


def scenarios(logs, smoke=False):
    for name, selection, total in prior.grid(logs):
        if not smoke or name == "clean" or name.endswith("/50/401"):
            yield name, selection, total


@lru_cache(maxsize=1)
def upstream():
    return github()


def compute(rows):
    return infer(rows, upstream())


def batch(work, pool, workers):
    it = iter(work.items())
    while chunk := list(islice(it, workers * 12)):
        ids, views = zip(*chunk, strict=True)
        results = pool.map(compute, views, chunksize=2) if pool else map(compute, views)
        yield from zip(ids, results, strict=True)


def group():
    return {arm: Counter() for arm in ARMS}


def evaluate(logs, dest, workers, smoke=False):
    if not logs or not 1 <= workers <= 8:
        raise ValueError("Invalid cohort or workers")
    refs = {
        cid: {k: y for k, y in prior.legacy.targets(rows).items() if k in CODES}
        for cid, rows in logs.items()
    }
    if any(set(y) != set(CODES) for y in refs.values()):
        raise ValueError("Technical reference incomplete")
    design = list(scenarios(logs, smoke))
    if len(design) != (10 if smoke else 136):
        raise ValueError("Unexpected scenario count")
    cached = {}
    original = {}
    report = {}
    pooled = defaultdict(lambda: defaultdict(group))
    rules = {k: group() for k in CODES}
    executor = (
        ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    )
    with (
        executor as pool,
        (dest / "ledger.jsonl").open("x", encoding="utf8", newline="\n") as ledger,
    ):
        for index, (name, selection, total) in enumerate(design):
            clean = name == "clean"
            parts = name.split("/")
            tag = "/".join(parts[:2])
            tasks = {}
            chosen = {}
            for cid, rows in logs.items():
                if not clean and cid not in selection:
                    continue
                view = prior.mutate(
                    rows,
                    parts[0],
                    selection.get(cid, {}),
                    0 if clean else int(parts[2]),
                )
                uid = c.key(cid, trace(view))
                chosen[cid] = uid
                if uid not in cached:
                    tasks[uid] = visible(view)
            if clean:
                original = chosen.copy()
            for uid, out in batch(tasks, pool, workers):
                probes = prior.probes(tasks[uid], out["probes"])
                cached[uid] = (out, probes)
                ledger.write(encode({"view": uid, **out}) + "\n")
            sums, hit = group(), group()
            cost = Counter()
            traps = defaultdict(Counter)
            selected_cost = Counter()
            ids = []
            for cid in logs:
                uid = chosen.get(cid, original[cid])
                out, checks = cached[uid]
                cost.update(out["cost"])
                if cid in chosen:
                    ids.append([c.key(cid), uid])
                    selected_cost.update(out["cost"])
                    for k, v in checks.items():
                        traps[k].update(v)
                for arm, row in out["predictions"].items():
                    origin = cached[original[cid]][0]["predictions"][arm]
                    metrics = measure(refs[cid], row, origin)
                    sums[arm].update(metrics)
                    if clean:
                        for k in CODES:
                            rules[k][arm].update(
                                measure({k: refs[cid][k]}, row, origin)
                            )
                    if cid in chosen:
                        hit[arm].update(metrics)
                        pooled[tag][cid][arm].update(metrics)
            ledger.write(
                encode(
                    {
                        "scenario": name,
                        "selected": ids,
                        "others": "clean",
                        "reference": {c.key(k): v for k, v in refs.items()}
                        if clean
                        else None,
                    }
                )
                + "\n"
            )
            report[name] = {
                "eligible": total,
                "selected": sum(map(len, selection.values())),
                "cases_selected": len(chosen),
                "all": {a: summary(v) for a, v in sums.items()},
                "affected": {a: summary(v) for a, v in hit.items()},
                "kg_cost_all": dict(cost),
                "kg_cost_affected": dict(selected_cost),
                "diagnostics_affected": dict(traps),
            }
            if index % 15 == 0:
                print(
                    f"Completed {index + 1}/{len(design)} scenarios, {len(cached)} distinct views",
                    flush=True,
                )
    paired = {}
    for tag in dict.fromkeys("/".join(name.split("/")[:2]) for name in report):
        groups = pooled[tag]
        units = {a: [groups[cid][a] for cid in sorted(groups)] for a in ARMS}
        paired[tag] = {"cases": len(groups), "methods": {}}
        for a, rows in units.items():
            counts = Counter()
            for d in rows:
                counts.update(d)
            paired[tag]["methods"][a] = {
                "pooled": summary(counts),
                "intervals": interval(rows),
                "primary_minus_method": interval(units[PRIMARY], rows),
            }
    return {
        "cases": len(logs),
        "events": sum(map(len, logs.values())),
        "unique_views": len(cached),
        "scenarios": report,
        "pooled_affected": paired,
        "by_rule": {
            k: {a: summary(v) for a, v in arm.items()} for k, arm in rules.items()
        },
    }
