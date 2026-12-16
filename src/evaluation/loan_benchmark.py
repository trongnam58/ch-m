"""Public fixed-rule replay. Gold is joined only after predictions have been emitted."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict

from src.kg.loan_workflow import (
    ACT,
    CASE,
    CHANNELS,
    LABELS,
    TIME,
    Application,
    Rule,
    attributes,
    evaluate,
    paired,
    plans,
)

GOLD = "public_workflow"
SPLITS = ("dev", "heldout_test")
ABLATION = "without_curated_scope"


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def partition(rules, items, graph, protocol):
    """Filter metadata at the data boundary, including the label-bearing public IDs."""
    entries = {entry["rule_id"]: Rule.proposal(entry) for entry in rules}
    scopes = {entry["rule_id"]: entry.get("trap_scope") for entry in rules}
    controls = plans(graph)
    if len(entries) != len(rules) or set(entries) != {f"R{i:02}" for i in range(1, 31)}:
        raise ValueError("Invalid public rule inventory")
    if any(
        entries[key].signature() != rule.signature() for key, rule in controls.items()
    ):
        raise ValueError("Control predicates differ from upstream")
    if protocol["channels"] != list(CHANNELS) or protocol["labels"] != list(LABELS):
        raise ValueError("Protocol and interpreter differ")
    fields = [ACT, TIME, *attributes(graph)]
    blind, gold = {s: [] for s in SPLITS}, {s: [] for s in SPLITS}
    seen_cases, seen_items, seen_rules = set(), set(), {}
    for item in items:
        split, rid = item["dataset_split"], item["rule_id"]
        original = item["benchmark_id"]
        events = item["events"]
        case_ids = {event[CASE] for event in events}
        if (
            len(case_ids) != 1
            or seen_cases.intersection(case_ids)
            or original in seen_items
        ):
            raise ValueError("Duplicate or ambiguous application or item")
        seen_cases.update(case_ids)
        seen_items.add(original)
        if split not in SPLITS or seen_rules.setdefault(rid, split) != split:
            raise ValueError("Ambiguous rule split")
        label, origin = item["ground_truth_label"], item["trace_origin"]
        if label not in LABELS or not origin.startswith(
            ("BPIC2017_REAL", "SEMANTIC_FAULT", "SYNTHETIC_")
        ):
            raise ValueError("Invalid workflow label or provenance")
        case_id = next(iter(case_ids))
        uid = hashlib.sha256(
            encode([case_id, entries[rid].signature()]).encode()
        ).hexdigest()
        blind[split].append(
            {
                "uid": uid,
                "predicate": json.loads(entries[rid].signature()),
                "events": [{k: e[k] for k in fields if k in e} for e in events],
            }
        )
        trap = scopes[rid]
        # These strata are reporting metadata only. Never feed them into paired().
        stratum = (
            "ordinary"
            if rid in controls
            else ("manual_scope" if trap == "rule" else "evidence_probe")
        )
        gold[split].append(
            {
                "domain": GOLD,
                "uid": uid,
                "benchmark_id": original,
                "case_id": case_id,
                "rule_id": rid,
                "workflow_label": label,
                "stratum": stratum,
                "origin": "real"
                if origin.startswith("BPIC2017_REAL")
                else "controlled",
            }
        )
    if seen_rules.keys() != entries.keys():
        raise ValueError("Missing rules")
    for split in SPLITS:
        rows = gold[split]
        profile = {
            "items": len(rows),
            "real": sum(r["origin"] == "real" for r in rows),
            "rules": len({r["rule_id"] for r in rows}),
        }
        if profile != protocol["splits"][split]:
            raise ValueError(f"Unexpected public split: {profile}")
        for records in (blind[split], gold[split]):
            records.sort(key=lambda r: r["uid"])
    return blind, gold


def predict(records, graph):
    allowed = {r.signature(): r for r in plans(graph, None).values()}
    fields = {ACT, TIME, *attributes(graph)}
    for row in records:
        if set(row) != {"uid", "predicate", "events"} or any(
            set(e) - fields for e in row["events"]
        ):
            raise ValueError("Unexpected data in prediction input")
        case = Application(row["events"])
        proposal = Rule(**row["predicate"])
        result = paired(case, proposal, allowed)
        # Benchmark-only ablation: execute even a rejected relation. This is never
        # passed to the raw screening or legal review paths.
        yield {
            "uid": row["uid"],
            **result,
            ABLATION: evaluate(case, proposal, CHANNELS[0]),
        }


def ratio(n, d):
    return n / d if d else None


def metrics(rows, channel):
    counts = Counter((g["workflow_label"], p[channel]["label"]) for g, p in rows)
    n = len(rows)
    matrix = {a: {b: counts[a, b] for b in LABELS} for a in LABELS}
    support = {a: sum(matrix[a].values()) for a in LABELS}
    f1 = {
        a: ratio(2 * counts[a, a], support[a] + sum(counts[b, a] for b in LABELS))
        for a in LABELS
    }
    abstained = sum(counts[a, "BASELESS"] for a in LABELS)
    refused = counts["BASELESS", "BASELESS"]
    report = {
        "n": n,
        "support": support,
        "confusion_gold_by_prediction": matrix,
        "per_class_f1": f1,
        "accuracy": ratio(sum(counts[k, k] for k in LABELS), n),
        "macro_f1": sum(f1.values()) / len(LABELS) if None not in f1.values() else None,
        "refusal_recall": ratio(refused, support["BASELESS"]),
        "false_refusal_rate": ratio(abstained - refused, n - support["BASELESS"]),
        "unsupported_decision_rate": ratio(
            support["BASELESS"] - refused, n - abstained
        ),
        "false_violation_rate": ratio(
            counts["ENTAILED", "CONTRADICTED"], support["ENTAILED"]
        ),
        "per_class_precision": {
            a: ratio(counts[a, a], sum(counts[b, a] for b in LABELS)) for a in LABELS
        },
        "per_class_recall": {a: ratio(counts[a, a], support[a]) for a in LABELS},
        "decided": n - abstained,
        "decision_coverage": ratio(n - abstained, n),
    }
    if channel != "external":
        active = [(g, p) for g, p in rows if p[channel]["active"]]
        report.update(
            active=len(active),
            active_coverage=ratio(len(active), n),
            active_accuracy=ratio(
                sum(g["workflow_label"] == p[channel]["label"] for g, p in active),
                len(active),
            ),
            reasons=dict(Counter(p[channel]["reason"] for _, p in rows)),
        )
    return report


def comparison(rows, first, second):
    pairs = Counter((p[first]["label"], p[second]["label"]) for _, p in rows)
    changes = [(g, p) for g, p in rows if p[first]["label"] != p[second]["label"]]
    result = {
        "n": len(rows),
        "from": first,
        "to": second,
        "transitions": {a: {b: pairs[a, b] for b in LABELS} for a in LABELS},
        "label_changes": len(changes),
        "change_rate": ratio(len(changes), len(rows)),
        "correct_to_wrong": sum(
            p[first]["label"] == g["workflow_label"] for g, p in changes
        ),
        "wrong_to_correct": sum(
            p[second]["label"] == g["workflow_label"] for g, p in changes
        ),
    }
    if second != "external":
        result.update(
            gained_active=sum(
                not p[first]["active"] and p[second]["active"] for _, p in rows
            ),
            lost_active=sum(
                p[first]["active"] and not p[second]["active"] for _, p in rows
            ),
        )
    return result


def summarize(rows, external):
    report = {c: metrics(rows, c) for c in CHANNELS}
    report["sensitivity"] = comparison(rows, *CHANNELS)
    report[ABLATION] = metrics(rows, ABLATION)
    report["scope_effect"] = comparison(rows, ABLATION, CHANNELS[0])
    if external:
        report["external"] = metrics(rows, "external")
        report["primary_vs_external"] = comparison(rows, CHANNELS[0], "external")
    return report


def validate_prediction(p):
    label, active = p.get("label"), p.get("active")
    n, v = p.get("triggers"), p.get("violations")
    reason = p.get("reason")
    if type(active) is not bool or label not in LABELS or not reason:
        raise ValueError("Invalid workflow prediction")
    if label == "BASELESS":
        if (
            active
            or n is not None
            or v is not None
            or reason in ("VACUOUS", "VIOLATION", "SATISFIED")
        ):
            raise ValueError("Refusal cannot be active or counted as a decision")
    elif (
        type(n) is not int
        or type(v) is not int
        or not 0 <= v <= n
        or active != (n > 0)
        or (label == "CONTRADICTED") != (v > 0)
        or reason != ("VIOLATION" if v else "SATISFIED" if n else "VACUOUS")
    ):
        raise ValueError("Inconsistent workflow decision")
    if not isinstance(p.get("witness_rows"), list) or any(
        type(i) is not int or i < 0 for i in p["witness_rows"]
    ):
        raise ValueError("Invalid witness positions")


def score(gold, predictions, external=None):
    """Fail closed on missing/extra items. No treating a missing prediction as BASELESS."""
    indexed = {r["uid"]: r for r in gold}
    if (
        not indexed
        or len(indexed) != len(gold)
        or any(
            r.get("domain") != GOLD or r.get("workflow_label") not in LABELS
            for r in gold
        )
    ):
        raise ValueError("Expected unique workflow gold")
    by_id = {p["uid"]: dict(p) for p in predictions}
    if len(by_id) != len(predictions) or by_id.keys() != indexed.keys():
        raise ValueError("Incomplete or duplicated prediction set")
    for pred in by_id.values():
        for c in (*CHANNELS, ABLATION):
            validate_prediction(pred.get(c, {}))
    if external is not None:
        join = "uid" if external and "uid" in external[0] else "benchmark_id"
        if any(set(p) != {join, "label"} for p in external):
            raise ValueError(
                "Expected external JSONL with uid,label or benchmark_id,label only"
            )
        by_public = {p[join]: p["label"] for p in external}
        if len(by_public) != len(external) or set(by_public) != {r[join] for r in gold}:
            raise ValueError(f"Expected one external prediction per {join}")
        for row in gold:
            label = by_public[row[join]]
            if label not in LABELS:
                raise ValueError("Invalid external label")
            by_id[row["uid"]]["external"] = {"label": label}
    rows = [(g, by_id[uid]) for uid, g in indexed.items()]
    report = {"domain": GOLD, "all": summarize(rows, external is not None)}
    if external is not None:
        report["peer_blinding"] = "nonblind" if join == "benchmark_id" else "uid_only"
    for group in ("origin", "stratum", "rule_id"):
        groups = defaultdict(list)
        for g, p in rows:
            groups[g[group]].append((g, p))
        report["by_" + group] = {
            k: summarize(v, external is not None) for k, v in sorted(groups.items())
        }
    return report


def published_comparison(report, audit):
    """Display only aggregates for the identical heldout cohort and class support."""
    cohorts = {
        "HELDOUT All (150)": report["all"],
        "HELDOUT Real Unaltered": report["by_origin"]["real"],
        "HELDOUT Fault-Injected": report["by_origin"]["controlled"],
    }
    result = {}
    for model, scores in audit["models"].items():
        result[model] = {}
        for name, local in cohorts.items():
            official = scores[name]
            ours = local[CHANNELS[0]]
            if official["n"] != ours["n"] or any(
                official["support"].get(k, 0) != ours["support"][k] for k in LABELS
            ):
                raise ValueError("Public cohort support mismatch")
            result[model][name] = {
                "n": ours["n"],
                "reported_accuracy_percent": official["acc"],
                "reported_macro_f1": official["macro_f1"],
                "local_accuracy_percent": 100 * ours["accuracy"],
                "local_macro_f1": ours["macro_f1"],
            }
    return result
