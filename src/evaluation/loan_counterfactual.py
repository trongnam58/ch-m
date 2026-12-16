"""Synthetic matched traces. Gold generation never calls the system under test."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import UTC, datetime, timedelta

from src.evaluation.loan_benchmark import encode, ratio
from src.kg import loan_workflow as wf

VARIANTS = ("positive", "negative", "missing", "censored", "irrelevant")
DOMAIN = "synthetic_workflow"


def uid(*values):
    return hashlib.sha256(encode(values).encode()).hexdigest()


def reference(rule, events, complete):
    """Independent oracle restricted to one candidate A and at most one B per trace."""
    left = [e for e in events if e[wf.ACT] == rule.a]
    right = [e for e in events if e[wf.ACT] == rule.b]
    if rule.template == "Not Co-Existence" and not left and len(right) == 1:
        return "ENTAILED" if complete else "BASELESS"
    if len(left) != 1 or len(right) > 1:
        raise ValueError("Unexpected synthetic trace cardinality")
    a = left[0]
    qualifies = True
    if rule.guard:
        attr, op, threshold = rule.guard
        if a.get(attr) is None:
            return "BASELESS"
        qualifies = a[attr] == threshold if op == "==" else a[attr] > threshold
    if rule.template == "Existence":
        if qualifies:
            return "ENTAILED"
        return "CONTRADICTED" if complete else "BASELESS"
    if rule.template == "Not Co-Existence":
        if right:
            return "CONTRADICTED"
        return "ENTAILED" if complete else "BASELESS"
    if not right or not a.get(wf.TIME) or not right[0].get(wf.TIME):
        return "BASELESS"
    b = right[0]
    dt = datetime.fromisoformat(b[wf.TIME]) - datetime.fromisoformat(a[wf.TIME])
    if dt == timedelta(0):
        raise ValueError("Indeterminate synthetic order")
    relation = qualifies and dt > timedelta(0)
    if rule.days:
        relation &= dt <= timedelta(days=rule.days)
    if rule.template.startswith("Chain"):
        relation &= not any(a[wf.TIME] < e[wf.TIME] < b[wf.TIME] for e in events)
    if rule.template.startswith("Not "):
        if relation:
            return "CONTRADICTED"
        return "ENTAILED" if complete else "BASELESS"
    if not complete:
        return "BASELESS"
    return "ENTAILED" if relation else "CONTRADICTED"


def family(rule, index, token):
    start = datetime(2016, 1, 1, tzinfo=UTC) + timedelta(
        seconds=int(token[:7], 16) % 31_000_000
    )
    seconds = 1 + int(token[24:34], 16) % 72000
    gap = (
        timedelta(days=rule.days)
        if rule.days and index % 2 == 0
        else timedelta(seconds=seconds)
    )

    def event(name, ts):
        return {wf.ACT: name, wf.TIME: ts.isoformat(), "auxiliary": token[8:16]}

    a = event(rule.a, start)
    if rule.guard:
        attr, op, threshold = rule.guard
        a[attr] = threshold if op == "==" else 1 + int(token[34:42], 16) % 96
    if rule.template == "Existence":
        good, bad = [a], [{**a, rule.guard[0]: 0}]
    elif rule.template == "Not Co-Existence":
        good, bad = [a], [a, event(rule.b, start + gap)]
    else:
        b = event(rule.b, start + gap)
        good = [a, b]
        if rule.days and index % 2 == 0:
            bad = [a, event(rule.b, start + gap + timedelta(microseconds=1))]
        elif rule.template.startswith("Chain") and index % 2 == 0:
            bad = [a, event("W_Handle leads", start + gap / 2), b]
        elif rule.guard and rule.template == "Precedence" and index % 2 == 0:
            bad = [{**a, rule.guard[0]: False if rule.guard[1] == "==" else 0}, b]
        else:
            bad = [a, event(rule.b, start - gap)]
        if rule.template.startswith("Not "):
            good, bad = bad, good
    missing = deepcopy(good)
    if rule.guard:
        if index % 2:
            missing[0].pop(rule.guard[0])
        else:
            missing[0][rule.guard[0]] = None
    elif rule.template == "Not Co-Existence":
        # Hide one of the two forbidden records, disclose partial observation.
        missing = [deepcopy(a)]
    else:
        missing[0][wf.TIME] = None
    censored = deepcopy(bad if rule.template == "Existence" else good)
    if rule.template == "Not Co-Existence":
        censored = [deepcopy(bad[1])]
    noise = deepcopy(good)
    noise[0]["auxiliary"] = token[16:24]
    # The same background stays fixed across all five interventions in a family.
    background = []
    for i in range(1 + int(token[42], 16) % 4):
        delta = timedelta(seconds=1 + int(token[43 + 4 * i : 47 + 4 * i], 16))
        position = start - gap - delta if i % 2 else start + gap + delta
        background.append(
            event(
                ("A_Submitted", "W_Handle leads", "A_Complete")[delta.seconds % 3],
                position,
            )
        )
    # Incomplete histories can still contain conclusive, monotonic witnesses.
    positive_complete = not (index % 2 == 0 and rule.template == "Existence")
    negative_complete = not (index % 2 == 0 and rule.template.startswith("Not "))
    samples = [
        (good, positive_complete),
        (bad, negative_complete),
        (missing, rule.template != "Not Co-Existence"),
        (censored, False),
        (noise, positive_complete),
    ]
    return [
        (
            sorted(
                deepcopy(rows + background),
                key=lambda r: uid(token, r[wf.ACT], r.get(wf.TIME)),
            ),
            flag,
        )
        for rows, flag in samples
    ]


def generate(graph, design):
    controls = wf.plans(graph)
    if len(controls) != 22:
        raise ValueError("Expected 22 workflow predicates")
    seen = set()
    for split in ("dev", "heldout_test"):
        blind, gold = [], []
        for key, rule in sorted(controls.items()):
            for index in range(design["families_per_rule_per_split"]):
                group = uid(design["seed"], key, index, split)
                if group in seen:
                    raise ValueError("Cross-split family")
                seen.add(group)
                samples = family(rule, index, group)
                for variant, (events, complete), target in zip(
                    VARIANTS,
                    samples,
                    ("ENTAILED", "CONTRADICTED", "BASELESS", "BASELESS", "ENTAILED"),
                    strict=True,
                ):
                    label = reference(rule, events, complete)
                    if label != target:
                        raise ValueError(f"Oracle mismatch {key} {variant}")
                    row = {
                        "predicate": dict(vars(rule)),
                        "events": events,
                        "complete_history": complete,
                    }
                    item = uid(row)
                    blind.append({"uid": item, **row})
                    gold.append(
                        {
                            "uid": item,
                            "domain": DOMAIN,
                            "family": group,
                            "complete_history": complete,
                            "rule_id": key,
                            "variant": variant,
                            "workflow_label": label,
                        }
                    )
        yield (
            split,
            sorted(blind, key=lambda r: r["uid"]),
            sorted(gold, key=lambda r: r["uid"]),
        )


def predict(rows, graph):
    allowed = {p.signature(): p for p in wf.plans(graph).values()}
    for row in rows:
        if set(row) != {"uid", "predicate", "events", "complete_history"}:
            raise ValueError("Unexpected field in synthetic inference")
        rule = allowed[wf.Rule(**row["predicate"]).signature()]
        observed = wf.evaluate(wf.Application(row["events"]), rule, wf.CHANNELS[0])
        state = wf.assess(rule, observed, complete_history=row["complete_history"])
        yield {
            "uid": row["uid"],
            "label": state,
            "finite_trace": observed["label"],
            "reason": "HISTORY_INCOMPLETE"
            if state != observed["label"]
            else observed["reason"],
            "witness_rows": observed["witness_rows"],
        }


def score(gold, predictions):
    reference_rows = {r["uid"]: r for r in gold}
    results = {r["uid"]: r for r in predictions}
    if (
        not gold
        or len(reference_rows) != len(gold)
        or len(results) != len(predictions)
        or results.keys() != reference_rows.keys()
    ):
        raise ValueError("Incomplete matched comparison")
    families = defaultdict(dict)
    by_rule = defaultdict(Counter)
    for item, g in reference_rows.items():
        r = results[item]
        group = families[g["family"]]
        if (
            g["domain"] != DOMAIN
            or g["variant"] in group
            or g["workflow_label"] not in wf.LABELS
            or r["label"] not in wf.LABELS
            or r.get("finite_trace") not in wf.LABELS
            or type(g.get("complete_history")) is not bool
            or g["workflow_label"]
            != {
                "positive": "ENTAILED",
                "negative": "CONTRADICTED",
                "irrelevant": "ENTAILED",
                "missing": "BASELESS",
                "censored": "BASELESS",
            }.get(g["variant"])
        ):
            raise ValueError("Invalid matched unit")
        group[g["variant"]] = (g, r)
        by_rule[g["rule_id"]][g["workflow_label"], r["label"]] += 1
    for group in families.values():
        if (
            set(group) != set(VARIANTS)
            or len({g["rule_id"] for g, _ in group.values()}) != 1
        ):
            raise ValueError("Broken family")

    def summary(conf):
        n = conf.total()
        support = {a: sum(conf[a, b] for b in wf.LABELS) for a in wf.LABELS}
        predicted = {b: sum(conf[a, b] for a in wf.LABELS) for b in wf.LABELS}
        f1 = {a: ratio(2 * conf[a, a], support[a] + predicted[a]) for a in wf.LABELS}
        return {
            "n": n,
            "support": support,
            "accuracy": sum(conf[a, a] for a in wf.LABELS) / n,
            "precision": {a: ratio(conf[a, a], predicted[a]) for a in wf.LABELS},
            "recall": {a: ratio(conf[a, a], support[a]) for a in wf.LABELS},
            "f1": f1,
            "macro_f1": sum(f1.values()) / 3 if None not in f1.values() else None,
            "false_refusal_rate": ratio(
                predicted["BASELESS"] - conf["BASELESS", "BASELESS"],
                n - support["BASELESS"],
            ),
            "unsupported_decision_rate": ratio(
                support["BASELESS"] - conf["BASELESS", "BASELESS"],
                n - predicted["BASELESS"],
            ),
            "false_violation_rate": ratio(
                conf["ENTAILED", "CONTRADICTED"], support["ENTAILED"]
            ),
            "decision_coverage": 1 - predicted["BASELESS"] / n,
        }

    return {
        "domain": DOMAIN,
        "families": len(families),
        "counterfactual_consistency": sum(
            all(g["workflow_label"] == p["label"] for g, p in f.values())
            for f in families.values()
        )
        / len(families),
        "irrelevant_invariance": sum(
            f["positive"][1]["label"] == f["irrelevant"][1]["label"]
            for f in families.values()
        )
        / len(families),
        "all": summary(sum(by_rule.values(), Counter())),
        "always_refuse_incomplete": summary(
            Counter(
                (
                    g["workflow_label"],
                    results[i]["finite_trace"] if g["complete_history"] else "BASELESS",
                )
                for i, g in reference_rows.items()
            )
        ),
        "by_rule": {k: summary(v) for k, v in sorted(by_rule.items())},
        "finite_trace_ablation": summary(
            Counter(
                (g["workflow_label"], results[i]["finite_trace"])
                for i, g in reference_rows.items()
            )
        ),
    }
