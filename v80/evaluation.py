"""Keep D1 (published), D2 (scale), D3 (paired stress) and D4 (sealed) distinct."""

import csv
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext

from v5.graph import ROOT, Graph, key
from v52.controls import NO, OFF, UNK, YES, visible
from v55 import engine, planner, policy
from v60.policy import Grant

from .core import Case, certificate, suggestions
from .explain import project, release_plan, render

CLAIMS = {YES, NO}
D1 = ROOT / "research/iciit2027/v70"
PUBLIC = ROOT / "downloads/loan_sources/Kienquang_1310a41/benchmark_items.json"


def rate(a, b):
    return a / b if b else None


def audit_archive():
    def read(version):
        with (D1.parent / version / "items.csv").open(
            encoding="utf-8-sig", newline=""
        ) as f:
            data = list(csv.DictReader(f))
        if len(data) != 300 or {int(r["row"]) for r in data} != set(range(1, 301)):
            raise ValueError("Incomplete published data")
        return sorted(data, key=lambda r: int(r["row"]))

    data = read("v70")
    baselines = {v: read(v) for v in ("v66", "v67", "v68", "v69")}
    for v, old in baselines.items():
        if any(
            a[k] != b[k]
            for a, b in zip(data, old, strict=True)
            for k in ("row", "rule", "split", "gold")
        ):
            raise ValueError("Unpaired D1 data " + v)
    if any(
        a["offline"] != b["v69"] for a, b in zip(data, baselines["v69"], strict=True)
    ):
        raise ValueError("Offline drift")

    def totals(rows):
        return {
            "n": len(rows),
            **{
                k: sum(r[k] == r["gold"] for r in rows)
                for k in ("offline", "raw", "grounded", "v69_raw")
            },
            "proof_violation": sum(
                r["strict_live"] == r["gold"] == "CONTRADICTED" for r in rows
            ),
            "baseless_outside": sum(
                r["gold"] == "BASELESS" and int(r["rule"][1:]) > 22 for r in rows
            ),
            "decisive": sum(
                r["grounded"] in ("ENTAILED", "CONTRADICTED") for r in rows
            ),
            "withheld": sum(r["viewer_result"] == "withheld" for r in rows),
        }

    return {
        "all": totals(data),
        "real": totals([r for r in data if r["origin"] == "BPIC2017_REAL"]),
        "role": "retrospective_only",
        "source": "v70/items.csv",
        "v80_evaluated": False,
    }


def compare(truth, pred):
    counts = Counter()
    engine.metric(truth, pred, counts)
    return counts


def evaluate_case(rows):
    case = Case(rows)
    g = case.graph
    code_key = key(g.case)
    # Identical simulated P2 visibility for every competing proof path.
    ids = frozenset(
        e.eid
        for e in g.events
        if e.eid and int(key("v80-scope", g.case, e.eid), 16) % 2 == 0
    )
    grant = Grant(g.case, "auditor", "audit", True, False, False, ids)
    findings = case.findings()
    for code, finding in findings.items():
        finding["access"] = release_plan(case, code, grant)
        if finding["decision"] in CLAIMS:
            packet = render(project(case, code, grant))
            finding["disclosure"] = packet["kind"]
            finding["evidence"] = packet.get("evidence", [])
            if (finding["access"].get("minimum") == 0) != (packet["kind"] == "exact"):
                raise ValueError("Access planner disagreement")
    return {
        "case_key": code_key,
        "findings": findings,
        "links": suggestions(g),
        "decisions": case.record["decisions"],
        "legal_verdict": None,
    }


def _stress(rows):
    data = policy.assess(rows, queue=False)
    g = Graph.build(visible(rows), key("blind-view")) if rows else None
    decisions = data["decisions"]
    strict = {
        k: (v if g and certificate(g, k, v) else UNK) for k, v in decisions.items()
    }
    return decisions, strict


def _csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def stress(logs, split, base, legacy, workers):
    # Only score after inference. No labels are passed to worker functions.
    _, _, truth = engine.load_ledger(legacy)
    results = {
        r["scenario"]: r for r in _csv(base / "scores.csv") if r["method"] == "v55"
    }
    documents = {r["scenario"]: r for r in _csv(base / "documents.csv")}
    cache = {}
    table = []
    seen = set()
    with (
        ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    ) as pool:
        for name, chosen, eligible, docs in engine.scenarios(logs, split):
            if name in seen:
                raise ValueError("Duplicate stress scenario")
            seen.add(name)
            if docs:
                entry = documents[name]
                if (
                    int(entry["tested"]) != len(chosen)
                    or int(entry["eligible"]) != eligible
                ):
                    raise ValueError("Different evidence probes")
                continue
            new = {uid: rows for uid, rows in chosen.values() if uid not in cache}
            answers = (
                pool.map(_stress, new.values(), chunksize=8)
                if pool
                else map(_stress, new.values())
            )
            cache.update(zip(new, answers, strict=True))
            for i, method in enumerate(("v80_recorded", "v80_stable")):
                counts = Counter()
                for cid, (uid, _) in chosen.items():
                    counts.update(compare(truth[cid], cache[uid][i]))
                if not i and any(
                    int(results[name][k]) != counts[k]
                    for k in (
                        "cases",
                        "decisions",
                        "wrong",
                        "detected",
                        "determinate",
                        "false_compliance",
                        "false_flags",
                    )
                ):
                    raise ValueError("Decision drift in " + name)
                table.append(dict(scenario=name, method=method, **scores(counts)))
    if seen != set(documents) | set(results) or len(seen) != (
        19 if split == "smoke" else 271
    ):
        raise ValueError("Missing stress scenarios")
    return table, list(documents.values()), len(cache)


def scores(c):
    keys = (
        "cases",
        "determinate",
        "decisions",
        "V",
        "wrong",
        "detected",
        "false_compliance",
        "false_flags",
        "unscored_claims",
        "inactive",
        "conflicts",
    )
    return dict(
        **{k: c[k] for k in keys},
        coverage=rate(c["decisions"], c["determinate"]),
        selective_error=rate(c["wrong"], c["decisions"]),
        recall=rate(c["detected"], c["V"]),
    )


def cohort(logs, base, legacy, workers):
    expected = {
        x["case_key"]: x["decisions"]
        for x in map(json.loads, (base / "decisions.jsonl").read_bytes().splitlines())
    }
    if expected.keys() != {key(cid) for cid in logs}:
        raise ValueError("Cohort mismatch")
    with (
        ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    ) as pool:
        packets = list(
            pool.map(evaluate_case, logs.values())
            if pool
            else map(evaluate_case, logs.values())
        )
    if (
        len(packets) != len(expected)
        or {p["case_key"]: p["decisions"] for p in packets} != expected
    ):
        raise ValueError("v5.5 parity failed")
    # Read the technical references and scores only after all case outputs exist.
    _, selected, truth = engine.load_ledger(legacy)
    views = {v: cid for cid, v in selected["clean"].items()}
    if truth.keys() != expected.keys() or len(views) != len(expected):
        raise ValueError("Unpaired references")
    arms = defaultdict(Counter)
    pairs = []
    with (legacy / "ledger.jsonl").open("rb") as stream:
        for entry in map(json.loads, stream):
            if entry.get("view") in views:
                cid = views.pop(entry["view"])
                for method, pred in entry["predictions"].items():
                    arms[method].update(compare(truth[cid], pred))
    if views:
        raise ValueError("Missing baseline predictions")
    queue = list(map(json.loads, (base / "queue.jsonl").read_bytes().splitlines()))
    scheduled, meta = planner.schedule(queue)
    if scheduled != queue:
        raise ValueError("Reconciliation plan drift")
    pending = {(p["case_key"], p["rule"]): p for p in queue}
    stats = Counter()
    by_rule = defaultdict(Counter)
    for packet in packets:
        cid = packet["case_key"]
        stable = {}
        for k, row in packet["findings"].items():
            pending_item = pending.pop((cid, k), None)
            if bool(row["requests"]) != bool(pending_item):
                raise ValueError("Queue mismatch")
            if pending_item:
                row["priority"] = pending_item["rank"]
            decision = row["decision"]
            stable[k] = decision if row["proof"] else UNK
            y = truth[cid][k]
            counts = Counter(
                pairs=1,
                reference_scored=y in CLAIMS,
                inactive=decision == OFF,
                conflict=decision == policy.CONFLICT,
                pending=bool(pending_item),
                explicit_action=any(r["action"] != "review" for r in row["requests"]),
                flagged=row["trace_flag"],
                recorded=decision in CLAIMS,
                stable=bool(row["proof"]),
                changes_with_one_insertion=bool(row["alternative"]),
                direct_p2=row.get("disclosure") == "exact",
                one_more_event=row["access"].get("minimum") == 1,
            )
            by_rule[k].update(counts)
            stats.update(counts)
        for method, pred in [
            ("v80_recorded", packet["decisions"]),
            ("v80_stable", stable),
        ]:
            arms[method].update(compare(truth[cid], pred))
        pairs.append(packet)
    if pending or any(x["cases"] != len(logs) for x in arms.values()):
        raise ValueError("Missing cases or obligations")
    return (
        pairs,
        dict(**stats, queue=meta),
        [dict(rule=k, **v) for k, v in sorted(by_rule.items())],
        [dict(method=k, **scores(v)) for k, v in sorted(arms.items())],
    )
