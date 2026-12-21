"""The only bridge from the v8.2 case API to the frozen loan workflow."""

import json
import tracemalloc
from collections import Counter, defaultdict
from statistics import median
from time import perf_counter_ns

from . import matched
from .workflow import (
    CONFLICT,
    FIELDS,
    NO,
    OFF,
    UNK,
    YES,
    bounded,
    budgets,
    channels,
    schedule,
)


def evaluate_case(rows, *, assertions=(), allowed_sources=None):
    """Private operator view. Do not export event IDs to participants."""
    from v52.controls import kg, visible
    from v80.core import Case

    from .finance import check

    if not rows:
        raise ValueError("An identified application is required")
    case = Case(rows)
    trace = {k: item["status"] for k, item in kg(visible(rows), False)["rules"].items()}
    findings = case.findings(probe=False)
    signals = channels(case.record, trace)
    audit = matched.compare(rows)
    for code, item in signals.items():
        finding = findings[code]
        if code in FIELDS and item["decision"] != OFF:
            item["source_check"] = check(
                case, code, assertions=assertions, allowed_sources=allowed_sources
            )
            item["reconcile"] = (
                item["source_check"] != "corroborated" or item["decision"] == CONFLICT
            )
        supported = bool(finding["proof"]) and item["source_check"] in (
            "corroborated",
            "not_requested",
        )
        item.update(
            proof_status=finding["proof_status"],
            technical_certificate=item["decision"] if supported else None,
            requests=finding["requests"],
            trace_status=trace[code],
        )
        if code in audit["kg"]:
            item["observation82"] = audit["kg"][code]
            item["sql_agrees"] = audit["kg"][code] == audit["sql"][code]
            if not item["sql_agrees"]:
                item["reconcile"] = True
                item["technical_certificate"] = None
    return {
        "rules": signals,
        "decisions": case.record["decisions"],
        "legal_verdict": None,
        "scope": "technical_only",
    }


def compare_cost(logs, rounds=4):
    """Both arms build their own normalized representation. Time excludes scoring."""
    values = list(logs.values())
    timings = defaultdict(list)
    peaks = {}
    for turn in range(rounds + 1):
        for backend in ("kg", "sql") if turn % 2 == 0 else ("sql", "kg"):
            start = perf_counter_ns()
            for rows in values:
                matched.evaluate(rows, backend)
            if turn:
                timings[backend].append((perf_counter_ns() - start) / 1e6)
    # SQLite native allocation isn't visible to tracemalloc.
    for backend in ("kg", "sql"):
        tracemalloc.start()
        try:
            for rows in values:
                matched.evaluate(rows, backend)
            peaks[backend] = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
    return {
        "rounds_ms": dict(timings),
        "median_ms": {k: median(t) for k, t in timings.items()},
        "python_heap_peak_bytes_only": peaks,
        "cases": len(values),
        "rules": 8,
    }


def robustness(logs):
    """Hide one owner. Domains include every preceding recorded creation in the case.

    The scope excludes missing creations. No result is promoted to a decision.
    """
    summary = Counter()
    by_rule = defaultdict(Counter)
    for rows in logs.values():
        events = matched.sem.normalize(rows)
        origins = [
            e
            for e in events
            if e.act == matched.sem.CREATE and e.eid and e.t is not None
        ]
        for e in events:
            if e.act != matched.sem.SENT or not e.eid or e.t is None:
                continue
            choices = [o.eid for o in origins if o.t < e.t]
            if len(choices) < 2:
                continue
            hidden = [
                dict(r, OfferID=None) if r["EventID"] == e.eid else r for r in rows
            ]
            result = bounded(
                hidden,
                [(e.eid, "OfferID", choices)],
                lambda x: matched.objects(matched.sem.normalize(x)),
            )
            summary.update(
                queries=1,
                alternatives=result["evaluated"],
                limits=int(result["scope"] == "limit"),
            )
            for k, r in result["rules"].items():
                by_rule[k][r["consensus"]] += 1
    return {
        "scope": "recorded_earlier_origins_only",
        "summary": dict(summary),
        "rules": {k: dict(v) for k, v in by_rule.items()},
    }


def evaluate_logs(logs, baseline, ledger, output):
    from v5.graph import key
    from v55.engine import load_ledger

    cases, signals = {}, {}
    counters = defaultdict(Counter)
    total = Counter()
    expected = {
        r["case_key"]: r["decisions"]
        for r in map(
            json.loads, (baseline / "decisions.jsonl").read_bytes().splitlines()
        )
    }
    if expected.keys() != {key(cid) for cid in logs}:
        raise ValueError("Unexpected baseline cohort")
    for cid, rows in sorted(logs.items()):
        alias = key(cid)
        result = evaluate_case(rows)
        if result["decisions"] != expected[alias]:
            raise ValueError("Decision drift from v5.5")
        signals[alias] = result["rules"]
        cases[alias] = result
        for code, record in result["rules"].items():
            totals = Counter(
                pairs=1,
                flag=int(record["flag"]),
                screen=int(record["screen"]),
                reconcile=int(record["reconcile"]),
                automatic=int(record["decision"] in (YES, NO)),
                recorded_V=int(record["decision"] == NO),
                stable=int(record["proof_status"].startswith("stable_")),
                source_required=int(record["source_check"] == "unverified"),
                certified=int(record["technical_certificate"] is not None),
            )
            if "observation82" in record:
                totals.update(matched=1, disagreement=int(not record["sql_agrees"]))
                totals["observed_" + record["observation82"]["state"]] += 1
            counters[code].update(totals)
            total.update(totals)
    queue = list(map(json.loads, (baseline / "queue.jsonl").read_bytes().splitlines()))
    pending = {
        (cid, k)
        for cid, controls in signals.items()
        for k, v in controls.items()
        if v["decision"] in (UNK, CONFLICT)
    }
    if pending != {(q["case_key"], q["rule"]) for q in queue}:
        raise ValueError("Incomplete review queue")
    ordered = schedule(queue, signals)
    _, _, labels = load_ledger(ledger)
    if labels.keys() != cases.keys():
        raise ValueError("Unpaired scoring")
    report = {
        "cases": len(cases),
        "events": sum(map(len, logs.values())),
        "stats": dict(total),
        "rules": {code: dict(v) for code, v in counters.items()},
        "budgets": {
            "original": budgets(queue, labels),
            "priority": budgets(ordered, labels),
            "priority_with_10pct_reserve": budgets(ordered, labels, 10),
        },
        "ambiguity": robustness(logs),
        "legal_verdict": None,
    }
    with (output / "operator.jsonl").open("x", encoding="utf8", newline="\n") as stream:
        for cid, item in cases.items():
            stream.write(
                json.dumps(
                    {"case_key": cid, **item},
                    ensure_ascii=False,
                    sort_keys=True,
                    allow_nan=False,
                )
                + "\n"
            )
    # Ordering, sources and actions only. Full traces remain in the operator file.
    with (output / "queue.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        import csv

        table = csv.writer(stream)
        table.writerow(
            [
                "rank",
                "case_key",
                "rule",
                "state",
                "screen",
                "signal",
                "reason",
                "sources",
                "new_cost",
            ]
        )
        for row in ordered:
            cid, code = row["case_key"], row["rule"]
            item = signals[cid][code]
            table.writerow(
                [
                    row["rank"],
                    cid,
                    code,
                    row["state"],
                    row["screen"],
                    item["signal"],
                    "|".join(item["reasons"]),
                    "|".join(sorted({x["source"] for x in row["tasks"]})),
                    row["new_cost"],
                ]
            )
    return report
