"""Reuse the frozen grid, controls and clustered intervals. All scoring is post-inference."""

import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from itertools import islice

from src.loan_v3 import common as c
from v5.graph import encode, key
from v40.provenance import trace
from v52 import benchmark as old
from v52 import experiment as frozen
from v52 import release
from v52.controls import ARMS, OFF, UNK, visible
from v401 import CODES

from .policy import CLAIMS, assess

PRIMARY = "kg_evidence"
STRICT = "kg_neuro_symbolic"
LOCAL = "kg_without_inventory_check"
METHODS = (*ARMS, LOCAL, PRIMARY)
BASE_PIN = "64f317ffcbf983d60dde7e066b7609dbd473bca2a35a71802b95a93e2613fad8"
DEV_MANIFEST = "1d92fb3918c6d6c23f65a9d3e4f00c481c13def733250c72b3dd92f5b7b85fdd"


def saved_controls():
    """Only the sealed dev run can supply cached controls. No references are used."""
    folder = release.BASE / "dev"
    if c.digest(folder / "manifest.json") != DEV_MANIFEST:
        raise ValueError("Different v5.2 dev manifest")
    manifest = frozen.inspect(folder, BASE_PIN, "dev")
    raw = (folder / "ledger.jsonl").read_bytes()
    if frozen.sha(raw) != manifest["files"]["ledger.jsonl"]:
        raise ValueError("Dev ledger changed")
    views = {}
    for line in raw.splitlines():
        entry = json.loads(line)
        if "view" in entry:
            views[entry["view"]] = entry["predictions"]
    if len(views) != manifest["unique_views"]:
        raise ValueError("Incomplete dev ledger")
    return views


def work(job):
    rows, fresh = job
    # The new decision never receives labels, old predictions, masks or indices.
    record = assess(rows)
    controls = old.compute(rows)["predictions"] if fresh else None
    return record, controls


def infer_new(tasks, pool, saved, workers):
    it = iter(tasks.items())
    while chunk := list(islice(it, 8 * workers)):
        jobs = [(rows, saved is None) for _, rows in chunk]
        out = pool.map(work, jobs, chunksize=2) if pool else map(work, jobs)
        for (uid, rows), (record, controls) in zip(chunk, out, strict=True):
            if saved is not None:
                controls = saved[uid]
            if set(controls) != set(ARMS) or any(
                set(p) != set(CODES) for p in controls.values()
            ):
                raise ValueError("Incomplete controls")
            for code, detail in record["details"].items():
                if (
                    controls["kg_observed"][code] != detail["observed"]
                    or controls[STRICT][code] != detail["strict_v52"]
                ):
                    raise ValueError("Old and new views differ")
            local = {
                k: v["before_inventory_check"] for k, v in record["details"].items()
            }
            yield (
                uid,
                record,
                controls
                | {
                    LOCAL: local or dict.fromkeys(CODES, OFF),
                    PRIMARY: record["decisions"],
                },
            )


def workload(record):
    review = record["review"]
    counts = Counter(record["decisions"].values())
    pending = counts[UNK] + counts["CONFLICT"]
    return Counter(
        applications=1,
        cases_to_review=int(pending > 0 or bool(record["case_flags"])),
        empty_traces=int("empty_trace" in record["case_flags"]),
        pairs_to_review=pending,
        conflicts=counts["CONFLICT"],
        inactive=counts[OFF],
        requests=len(review["demands"]),
        documents=len(review["documents"]),
        joint_cost=review["joint_cost"],
        independent_cost=review["independent_cost"],
    )


def transitions(ref, prediction):
    """Count both true and false gains. Never treat a correct guess as proof."""
    d = Counter()
    for k, y in ref.items():
        if y not in CLAIMS:
            continue
        a = prediction[STRICT][k]
        b = prediction[PRIMARY][k]
        d["eligible"] += 1
        d["strict_withheld"] += a not in CLAIMS
        d["new_withheld"] += b not in CLAIMS
        d["newly_correct"] += a not in CLAIMS and b == y
        d["newly_wrong"] += a not in CLAIMS and b in CLAIMS and b != y
        d["dropped_correct"] += a == y and b not in CLAIMS
        d["changed_claim"] += a in CLAIMS and b in CLAIMS and a != b
        # Offline candidate only. A weaker scope can require less evidence.
        d["review_candidates"] += b not in CLAIMS and prediction["kg_observed"][k] == y
    return d


def transition_summary(d):
    out = {
        k: d[k]
        for k in (
            "eligible",
            "strict_withheld",
            "new_withheld",
            "newly_correct",
            "newly_wrong",
            "dropped_correct",
            "changed_claim",
            "review_candidates",
        )
    }
    for metric, num, den in (
        ("recovered_fraction", "newly_correct", "strict_withheld"),
        ("avoidable_proxy", "review_candidates", "new_withheld"),
    ):
        out[metric] = out[num] / out[den] if out[den] else None
    return out


def group():
    return {arm: Counter() for arm in METHODS}


def pairs(pooled):
    # As in v5.2 all seeds for one application share one bootstrap weight.
    for tag, groups in pooled.items():
        units = {a: [groups[cid][a] for cid in sorted(groups)] for a in METHODS}
        primary = Counter()
        for sample in units[PRIMARY]:
            primary.update(sample)
        main = old.summary(primary)
        for method, rows in units.items():
            total = Counter()
            for d in rows:
                total.update(d)
            estimates = old.summary(total)
            differences = old.interval(units[PRIMARY], rows)
            for name, interval in old.interval(rows).items():
                lo, hi = interval["percentile_95"] or (None, None)
                delta = differences[name]
                dlo, dhi = delta["percentile_95"] or (None, None)
                yield {
                    "group": tag,
                    "cases": len(groups),
                    "method": method,
                    "metric": name,
                    "estimate": estimates[name],
                    "low": lo,
                    "high": hi,
                    "draws": interval["valid"],
                    "evidence_minus_method": (
                        main[name] - estimates[name]
                        if main[name] is not None and estimates[name] is not None
                        else None
                    ),
                    "evidence_minus_method_low": dlo,
                    "evidence_minus_method_high": dhi,
                    "delta_draws": delta["valid"],
                }


def evaluate(logs, dest, split, workers, saved=None):
    if saved is not None and split != "dev":
        raise ValueError("Cached controls only apply to dev")
    if not logs or not 1 <= workers <= 8:
        raise ValueError("Bad sample or parallelism")
    references = {
        cid: {k: y for k, y in old.prior.legacy.targets(rows).items() if k in CODES}
        for cid, rows in logs.items()
    }
    if any(set(row) != set(CODES) for row in references.values()):
        raise ValueError("Missing reference rule")
    clean, cache, reports = {}, {}, {}
    by_rule = {k: group() for k in CODES}
    pooled = defaultdict(lambda: defaultdict(group))
    grid = list(old.scenarios(logs, smoke=split == "smoke"))
    if len(grid) != (10 if split == "smoke" else 136) or grid[0][0] != "clean":
        raise ValueError("Unexpected protocol grid")
    pool = ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    with (
        pool as executor,
        (dest / "ledger.jsonl").open("x", encoding="utf8", newline="\n") as ledger,
        (dest / "review.jsonl").open("x", encoding="utf8", newline="\n") as reviews,
    ):
        for number, (name, selection, total) in enumerate(grid, 1):
            original = name == "clean"
            tag = "/".join(name.split("/")[:2])
            chosen, tasks = {}, {}
            for cid, rows in logs.items():
                if not original and cid not in selection:
                    continue
                data = (
                    rows
                    if original
                    else old.prior.mutate(
                        rows,
                        name.split("/")[0],
                        selection[cid],
                        int(name.split("/")[-1]),
                    )
                )
                uid = c.key(cid, trace(data))
                chosen[cid] = uid
                if uid not in cache:
                    tasks[uid] = visible(data)
            if original:
                clean = chosen.copy()
            for uid, record, predictions in infer_new(tasks, executor, saved, workers):
                workload_counts = workload(record)
                cache[uid] = (predictions, workload_counts)
                ledger.write(
                    encode(
                        {
                            "view": uid,
                            "predictions": predictions,
                            "workload": dict(workload_counts),
                            "proof_digest": key(record["details"]),
                        }
                    )
                    + "\n"
                )
                if original:
                    reviews.write(encode(dict(view=uid, **record)) + "\n")
            scores = {"all": group(), "affected": group()}
            costs = {"all": Counter(), "affected": Counter()}
            changes = {"all": Counter(), "affected": Counter()}
            for cid, ref in references.items():
                uid = chosen.get(cid, clean[cid])
                pred, load = cache[uid]
                scopes = ("all", "affected") if cid in chosen else ("all",)
                movement = transitions(ref, pred)
                for scope in scopes:
                    costs[scope].update(load)
                    changes[scope].update(movement)
                for arm, answer in pred.items():
                    metrics = old.measure(ref, answer, cache[clean[cid]][0][arm])
                    for scope in scopes:
                        scores[scope][arm].update(metrics)
                    if cid in chosen:
                        pooled[tag][cid][arm].update(metrics)
                    if original:
                        for k in CODES:
                            by_rule[k][arm].update(
                                old.measure({k: ref[k]}, {k: answer[k]})
                            )
            ledger.write(
                encode(
                    {
                        "scenario": name,
                        "selected": [[c.key(cid), uid] for cid, uid in chosen.items()],
                        "others": "clean",
                        "reference": {c.key(k): v for k, v in references.items()}
                        if original
                        else None,
                    }
                )
                + "\n"
            )
            reports[name] = dict(
                eligible_units=total,
                affected_cases=len(chosen),
                selected_units=sum(map(len, selection.values())),
                workload={s: dict(v) for s, v in costs.items()},
                changes={s: transition_summary(v) for s, v in changes.items()},
                **{
                    s: {a: old.summary(d) for a, d in part.items()}
                    for s, part in scores.items()
                },
            )
            if number in (1, len(grid)) or number % 30 == 0:
                print(
                    f"{number}/{len(grid)} scenarios, {len(cache)} unique views",
                    flush=True,
                )
    if saved is not None and saved.keys() != cache.keys():
        raise ValueError("Not the pinned development cohort")
    return {
        "cases": len(logs),
        "events": sum(map(len, logs.values())),
        "unique_views": len(cache),
        "by_rule": {
            k: {a: old.summary(d) for a, d in row.items()} for k, row in by_rule.items()
        },
        "scenarios": reports,
    }, pairs(pooled)
