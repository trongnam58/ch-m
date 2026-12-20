"""Join immutable v5.3 outputs to blind inference, then score review priorities."""

import csv
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext

from src.loan_v3 import common as c
from v5.graph import Graph, encode, key, sha
from v40.provenance import trace
from v52 import benchmark
from v52.controls import NO, OFF, UNK, YES, visible
from v53 import __main__ as frozen
from v53.benchmark import PRIMARY

from .budget import budgets, strata
from .routing import queue_rows, route_full

PIN = "ec344d4000ecd961b94d1c30d5b686e93c1de88317267e59d23ea5188fe0bac0"
MANIFESTS = {
    "dev": "8a9b868a3848c6fbc9b72b580caba030edfbbe1a0f5b04da11331fe8221bb4a6",
    "smoke": "e47eec224dffa6d7337defcf7c168b4e57df31cfa7c02f08d18abe5ca6a53b81",
}


def manifest(folder, split):
    digest = sha((folder / "manifest.json").read_bytes())
    if split in MANIFESTS and digest != MANIFESTS[split]:
        raise ValueError("Wrong v5.3 baseline manifest")
    return digest, frozen.inspect(folder, split, PIN)


def make_views(logs, split):
    for name, selected, _ in benchmark.scenarios(logs, smoke=split == "smoke"):
        chosen = {}
        for cid, rows in logs.items():
            clean = name == "clean"
            if not clean and cid not in selected:
                continue
            view = (
                rows
                if clean
                else benchmark.prior.mutate(
                    rows, name.split("/")[0], selected[cid], int(name.split("/")[-1])
                )
            )
            chosen[c.key(cid)] = (c.key(cid, trace(view)), visible(view))
        yield name, chosen


def infer(logs, split, workers):
    cache, scenarios, clean = {}, {}, []
    pool = ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    with pool as executor:
        for n, (name, chosen) in enumerate(make_views(logs, split), 1):
            scenarios[name] = {cid: uid for cid, (uid, _) in chosen.items()}
            todo = {uid: data for uid, data in chosen.values() if uid not in cache}
            jobs = (
                executor.map(route_full, todo.values(), chunksize=4)
                if executor
                else map(route_full, todo.values())
            )
            for uid, (decisions, work, trace_flags, pending) in zip(
                todo, jobs, strict=True
            ):
                # Retain just the priority flags for stress on official data.
                flags = {k: {"priority": row["priority"]} for k, row in work.items()}
                cache[uid] = (
                    decisions,
                    flags,
                    trace_flags,
                    pending if split == "dev" or name == "clean" else None,
                )
            if name == "clean":
                for cid, uid in scenarios[name].items():
                    clean.extend(queue_rows(cid, uid, cache[uid][3]))
            if n % 30 == 0 or n in (1, 10, 136):
                print(f"Queue {n} scenarios, {len(cache)} distinct views", flush=True)
    clean.sort(key=lambda row: (row["tier"], row["case_key"], row["rule"]))
    return cache, scenarios, clean


def targets(folder, split, cache, scenarios):
    # The ledger never reaches workers. Parity covers all 22 outcomes, not just pending pairs.
    digest, meta = manifest(folder, split)
    path = folder / "ledger.jsonl"
    checked, seen, proofs = set(), set(), {}
    labels = None
    with path.open("rb") as f:
        for line in f:
            entry = json.loads(line)
            if "view" in entry:
                uid = entry["view"]
                states, _, base, _ = cache[uid]
                expected = {
                    k
                    for k, v in states.items()
                    if v in (UNK, "CONFLICT")
                    and entry["predictions"]["kg_trace"][k] == NO
                }
                if (
                    uid in checked
                    or states != entry["predictions"][PRIMARY]
                    or base != expected
                ):
                    raise ValueError("Review changed the underlying decisions")
                checked.add(uid)
                proofs[uid] = entry["proof_digest"]
            else:
                name = entry["scenario"]
                if name in seen or scenarios[name] != dict(entry["selected"]):
                    raise ValueError("Scenario drift")
                seen.add(name)
                if name == "clean":
                    labels = entry["reference"]
    if (
        seen != scenarios.keys()
        or checked != cache.keys()
        or not labels
        or labels.keys() != scenarios["clean"].keys()
        or len(cache) != meta["unique_views"]
        or manifest(folder, split)[0] != digest
    ):
        raise ValueError("Incomplete ledger or changed input")
    if any(
        row["proof_digest"] != proofs[uid]
        for uid in scenarios["clean"].values()
        for row in cache[uid][3].values()
    ):
        raise ValueError("Changed KG proof")
    return labels


def csv_file(path, fields, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_queue(dest, queue):
    groups = defaultdict(list)
    keys = set()
    with (dest / "queue.jsonl").open("x", encoding="utf8", newline="\n") as f:
        for row in queue:
            pair = row["case_key"], row["rule"]
            if pair in keys or row["state"] not in {UNK, "CONFLICT"}:
                raise ValueError("Invalid pending pair")
            keys.add(pair)
            f.write(encode(row) + "\n")
            for t in row["tasks"]:
                groups[t["lookup"]].append((row, t))
    records = []
    for lookup, linked in groups.items():
        first, task = linked[0]
        group = (first["case_key"], task["source"], task["target"])
        if any((r["case_key"], t["source"], t["target"]) != group for r, t in linked):
            raise ValueError("Mismatched lookup target")
        records.append(
            {
                "case_key": first["case_key"],
                "lookup": lookup,
                "source": task["source"],
                "target": task["target"],
                "tasks": len(linked),
                "rules_and_anchor_rows": " | ".join(
                    r["rule"] + " @ " + str(t["anchor"]) for r, t in linked
                ),
            }
        )
    csv_file(
        dest / "lookups.csv",
        ["case_key", "lookup", "source", "target", "tasks", "rules_and_anchor_rows"],
        records,
    )
    focus = [
        t
        for r in queue
        if r["missing_witness"]
        for t in r["tasks"]
        if not t["source"].startswith("review_")
    ]
    return {
        "pairs": len(queue),
        "cases": len({r["case_key"] for r in queue}),
        "tiers": [sum(r["tier"] == i for r in queue) for i in range(3)],
        "tasks": sum(map(len, groups.values())),
        "lookups": len(groups),
        "missing_tasks": len(focus),
        "missing_lookups": len({t["lookup"] for t in focus}),
    }


def alias(rows):
    g = Graph.build(visible(rows), key("blind-view"))
    start = next((e.time for e in g.events if e.time is not None), 0)
    return key(
        sorted(
            (e.act, e.life, e.time is None, 0 if e.time is None else e.time - start)
            for e in g.events
        )
    )


def neural_data(logs, cache, scenarios, labels):
    aliases = {c.key(k): alias(rows) for k, rows in logs.items()}
    for name, chosen in scenarios.items():
        for cid, uid in chosen.items():
            for row in queue_rows(cid, uid, cache[uid][3]):
                yield dict(
                    row,
                    alias_key=aliases[cid],
                    scenario=name,
                    truth=labels[cid][row["rule"]],
                )


def score(dest, cache, scenarios, labels):
    totals = defaultdict(Counter)
    by_rule = defaultdict(Counter)
    for name, chosen in scenarios.items():
        groups = ("clean",) if name == "clean" else ("stress", name.split("/")[0], name)
        for method in ("trace", "positive", "context"):
            for group in groups:
                totals[group, method]["cases"] += len(chosen)
        for cid, uid in chosen.items():
            verdicts, work, baseline, _ = cache[uid]
            context = {k for k, row in work.items() if row["priority"]}
            counts = Counter(labels[cid].values())
            for k, y in labels[cid].items():
                if y == NO:
                    counts[
                        {NO: "confirmed", YES: "wrong_yes", OFF: "inactive"}.get(
                            verdicts[k], "pending"
                        )
                    ] += 1
                if k in work:
                    by_rule[groups[0], k][
                        "priority" if k in context else "other", y
                    ] += 1
            for method, flags in (
                ("trace", baseline),
                ("positive", set(work)),
                ("context", context),
            ):
                parts = counts.copy()
                parts["flagged_cases"] += bool(flags)
                parts.update("flag_" + labels[cid][k] for k in flags)
                for group in groups:
                    totals[group, method].update(parts)
    rows = []
    for (group, method), n in sorted(totals.items()):
        tp, fp = n["flag_" + NO], n["flag_" + YES]
        if (
            n[NO] != n["confirmed"] + n["inactive"] + n["wrong_yes"] + n["pending"]
            or tp > n["pending"]
        ):
            raise ValueError("Invalid outcome partition")
        rows.append(
            {
                "scope": group,
                "method": method,
                "cases": n["cases"],
                "flagged_cases": n["flagged_cases"],
                "V": n[NO],
                "S": n[YES],
                "automatic": n["confirmed"],
                "inactive_V": n["inactive"],
                "wrong_yes": n["wrong_yes"],
                "pending_V": n["pending"],
                "selected_V": tp,
                "selected_S": fp,
                "selected_U": n["flag_" + UNK],
                "selected_OFF": n["flag_" + OFF],
                "precision": tp / (tp + fp) if tp + fp else None,
                "fpr": fp / n[YES] if n[YES] else None,
                "recall_pending": tp / n["pending"] if n["pending"] else None,
                "uncovered_V": n[NO] - tp - n["confirmed"],
            }
        )
    fields = [
        tier + "_" + label
        for tier in ("priority", "other")
        for label in (YES, NO, UNK, OFF)
    ]
    per_rule = [
        {
            "scope": group,
            "rule": code,
            **{
                tier + "_" + label: n[tier, label]
                for tier in ("priority", "other")
                for label in (YES, NO, UNK, OFF)
            },
        }
        for (group, code), n in sorted(by_rule.items())
    ]
    csv_file(dest / "scores.csv", list(rows[0]), rows)
    csv_file(dest / "by_rule.csv", ["scope", "rule", *fields], per_rule)
    routed = {uid: data[:3] for uid, data in cache.items()}
    budgets_rows = budgets(strata(routed, scenarios, labels, NO))
    csv_file(dest / "budget.csv", list(budgets_rows[0]), budgets_rows)
    return rows, budgets_rows
