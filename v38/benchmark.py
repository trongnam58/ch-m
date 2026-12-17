"""Paired experiment on read-only views. Cache by view within a run, never by gold."""

import gc
import statistics
import tracemalloc
from collections import Counter, defaultdict
from dataclasses import replace
from time import perf_counter

from src.loan_v3 import common

from . import CODES, PLAN, VERSION, engine, faults, metrics, oracle


def predict(view, methods):
    if list(methods) != list(PLAN["methods"]):
        raise ValueError("All seven methods required")
    # Do not reveal original row order, holes left by deleted events or offsets.
    ordered = sorted(
        view, key=lambda e: (e.time is None, e.time or 0, common.key(e.signature()))
    )
    blind = tuple(replace(e, pos=i) for i, e in enumerate(ordered))
    predictions = {}
    for name, run in methods.items():
        panel, ranks = run(blind)
        ranking = {ordered[i].pos: v for i, v in ranks.items()}
        predictions[name] = ({k: p["status"] for k, p in panel.items()}, ranking)
        if name == "B6":
            symbolic = panel
        if name == "B7" and panel != symbolic:
            raise ValueError("Ranking altered symbolic proof")
    return predictions


def scenario_stream(logs, profile):
    for label, selected, total, n in faults.scenarios(
        logs, PLAN["seeds"] if profile == "full" else PLAN["seeds"][:1]
    ):
        if profile == "smoke" and label != "clean" and label.split("/")[2] != "20":
            continue
        yield label, selected, total, n


def evaluate(logs, methods, profile, ledger):
    if not logs or profile not in ("smoke", "dev", "full"):
        raise ValueError("Invalid cohort or profile")
    cache = {}
    targets = {cid: oracle.clean_labels(rows) for cid, rows in logs.items()}
    plain = {
        cid: {k: p["status"] for k, p in engine.flat_panel(rows).items()}
        for cid, rows in logs.items()
    }
    paired = []
    secondary = defaultdict(list)
    report = {}

    def obtain(cid, rows):
        fingerprint = common.key([e.signature() for e in rows], [e.pos for e in rows])
        if (cid, fingerprint) not in cache:
            outputs = predict(rows, methods)
            supported = oracle.surviving(logs[cid], rows)
            stats = {
                name: metrics.score(targets[cid], p, supported, plain[cid])
                for name, (p, ranking) in outputs.items()
            }
            cache[cid, fingerprint] = (outputs, stats)
            record = {
                "case": common.key(cid),
                "view": fingerprint,
                "targets": targets[cid],
                "certifiable": supported,
                "predictions": {
                    name: {
                        "status": p,
                        "documents": {
                            str(i): [common.key(cid, x) for x in v]
                            for i, v in rank.items()
                        },
                    }
                    for name, (p, rank) in outputs.items()
                },
            }
            ledger.write(common.encode(record) + "\n")
        return fingerprint, cache[cid, fingerprint]

    for label, chosen, total, n in scenario_stream(logs, profile):
        fault = label.split("/")[0]
        counts = {name: Counter() for name in methods}
        affected = {name: Counter() for name in methods}
        assignment = []
        for cid, original in logs.items():
            positions = chosen.get(cid, set())
            view = faults.apply(original, fault, positions)
            fingerprint, (outputs, values) = obtain(cid, view)
            if positions or label == "clean":
                assignment.append([common.key(cid), fingerprint, sorted(positions)])
            recovery = {}
            for name, stats in values.items():
                counts[name].update(stats)
                if positions or label == "clean":
                    affected[name].update(stats)
                if fault == "E03" and positions and name in ("B6", "B7"):
                    cost = metrics.document_cost(original, positions, outputs[name][1])
                    counts[name].update(cost)
                    affected[name].update(cost)
                    recovery[name] = cost["recovered"] / cost["requests"]
            if label == "clean" and any(t != "INACTIVE" for t in targets[cid].values()):
                paired.append(
                    (
                        bool(values["B5"]["false_support"]),
                        bool(values["B6"]["false_support"]),
                    )
                )
            if label.startswith("E03/MCAR/20/") and recovery:
                secondary[cid].append(recovery["B7"] - recovery["B6"])
        ledger.write(
            common.encode(
                {
                    "scenario": label,
                    "changed_views": assignment,
                    "others": "same as clean",
                }
            )
            + "\n"
        )
        report[label] = {
            "eligible_events": total,
            "changed_events": n,
            "realized_rate": metrics.ratio(n, total),
            "affected_applications": len(assignment),
            "all": metrics.aggregate(counts),
            "affected": metrics.aggregate(affected),
        }
    for run in report.values():
        for name, s in run["all"].items():
            base = report["clean"]["all"][name]
            for key in ("overall_accuracy", "coverage", "macro_f1"):
                s[key + "_drop"] = (
                    None if s[key] is None or base[key] is None else base[key] - s[key]
                )
    return {
        "version": VERSION,
        "profile": profile,
        "applications": len(logs),
        "views": len(cache),
        "paired": metrics.paired(paired, secondary),
        "scenarios": report,
        "legal_accuracy": "not measured",
        "human_benefit": "not measured",
    }


def profile_cost(logs, methods, rounds=7):
    """Score latency separately from memory. Never reward cached predictions."""

    def run(name):
        return [methods[name](rows) for rows in logs.values()]

    order = list(methods)
    times = defaultdict(list)
    peaks = {}
    for name in order:
        run(name)
    for i in range(rounds):
        for name in order[i % len(order) :] + order[: i % len(order)]:
            gc.collect()
            start = perf_counter()
            run(name)
            times[name].append(perf_counter() - start)
    for name in order:
        gc.collect()
        tracemalloc.start()
        try:
            run(name)
            peaks[name] = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
    return {
        name: {
            "seconds": t,
            "median_seconds": statistics.median(t),
            "pairs_per_second": len(logs) * len(CODES) / statistics.median(t),
            "peak_python_bytes": peaks[name],
        }
        for name, t in times.items()
    }
