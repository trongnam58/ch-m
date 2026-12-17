"""Evaluation only. Reference links and perturbation keys stay outside all seven methods."""

from collections import Counter

import numpy as np
from scipy.stats import binomtest

from . import CODES, PLAN


def ratio(x, n):
    return x / n if n else None


def document_cost(original, positions, ranking):
    by_pos = {e.pos: e for e in original}
    budget = PLAN["retrieval"]["budget"]
    result = Counter()
    for i in positions:
        event = by_pos[i]
        truth = event.offer
        guesses = ranking.get(i, [])
        if not truth:
            raise ValueError("Missing clean target")
        index = guesses.index(truth) + 1 if truth in guesses else None
        found = index is not None and index <= budget
        result.update(
            requests=1,
            opened=index if found else min(len(guesses), budget),
            recovered=int(found),
            first=int(index == 1),
            multi=int(len(guesses) > 1),
            multi_first=int(len(guesses) > 1 and index == 1),
        )
    return result


def score(target, prediction, survives, application):
    counts = Counter()
    if set(target) != set(CODES) or set(prediction) != set(CODES):
        raise ValueError("Incomplete rule matrix")
    for k, label in target.items():
        pred = prediction[k]
        if pred not in {"SATISFIED", "VIOLATION", "CONFLICT", "INACTIVE", "UNKNOWN"}:
            raise ValueError("Unknown prediction")
        counts["cases_rules"] += 1
        if label == "INACTIVE":
            counts["inactive"] += 1
            counts["inactive_claims"] += int(pred in ("SATISFIED", "VIOLATION"))
            continue
        asserted = pred in ("SATISFIED", "VIOLATION")
        pos = label == "SATISFIED"
        counts.update(
            active=1,
            decisions=int(asserted),
            right=int(pred == label),
            wrong=int(asserted and pred != label),
            satisfied=int(pos),
            violations=int(not pos),
            false_support=int(not pos and pred == "SATISFIED"),
            false_violation=int(pos and pred == "VIOLATION"),
            unverified_pass=int(pred == "SATISFIED" and not survives[k]),
            claims_pass=int(pred == "SATISFIED"),
            abstentions=int(not asserted),
            conflicts=int(pred == "CONFLICT"),
            lost_activation=int(pred == "INACTIVE"),
            certifiable=int(survives[k]),
            avoidable=int(survives[k] and not asserted),
            cross_offer_opportunities=int(application[k] == "SATISFIED" and not pos),
            cross_offer_support=int(
                application[k] == "SATISFIED" and not pos and pred == "SATISFIED"
            ),
        )
        name = "positive" if pos else "negative"
        counts[name + "_hit"] += int(pred == label)
    return counts


def summary(counts):
    c = Counter(counts)
    values = dict(counts)
    for name, numerator, denominator in (
        ("coverage", "decisions", "active"),
        ("overall_accuracy", "right", "active"),
        ("conditional_accuracy", "right", "decisions"),
        ("unsafe_per_claim", "wrong", "decisions"),
        ("unsafe_per_active", "wrong", "active"),
        ("unverified_pass_rate", "unverified_pass", "claims_pass"),
        ("false_support_rate", "false_support", "violations"),
        ("false_violation_rate", "false_violation", "satisfied"),
        ("abstention_rate", "abstentions", "active"),
        ("avoidable_fraction", "avoidable", "abstentions"),
        ("missed_visible_fraction", "avoidable", "certifiable"),
        ("cross_offer_error", "cross_offer_support", "cross_offer_opportunities"),
        ("retrieval_top1", "first", "requests"),
        ("retrieval_multi_top1", "multi_first", "multi"),
        ("retrieval_recall", "recovered", "requests"),
        ("opens_per_request", "opened", "requests"),
        ("opens_per_recovery", "opened", "recovered"),
    ):
        values[name] = ratio(c[numerator], c[denominator])
    f1s = []
    for key, total, fp in (
        ("positive", "satisfied", "false_support"),
        ("negative", "violations", "false_violation"),
    ):
        tp = c[key + "_hit"]
        values[key + "_precision"] = ratio(tp, tp + c[fp])
        values[key + "_recall"] = ratio(tp, c[total])
        values[key + "_f1"] = ratio(2 * tp, tp + c[fp] + c[total])
        if c[total]:
            f1s.append(values[key + "_f1"])
    values["macro_f1"] = sum(f1s) / 2 if len(f1s) == 2 else None
    return values


def paired(primary, secondary):
    a = sum(x and not y for x, y in primary)
    b = sum(y and not x for x, y in primary)
    data = np.asarray([np.mean(s) for _, s in sorted(secondary.items()) if s])
    interval = None
    if len(data) > 1:
        rng = np.random.default_rng(PLAN["statistics"]["seed"])
        means = rng.choice(
            data, size=(PLAN["statistics"]["bootstrap"], len(data)), replace=True
        ).mean(axis=1)
        interval = np.quantile(means, [0.025, 0.975]).tolist()
    return {
        "primary": {
            "unit": "application with at least one false support",
            "n": len(primary),
            "B5_only": a,
            "B6_only": b,
            "discordant": a + b,
            "two_sided_p": float(binomtest(a, a + b).pvalue) if a + b else None,
        },
        "secondary": {
            "unit": "application with E03 MCAR 20% requests, average over represented seeds",
            "n": len(data),
            "B7_minus_B6_recovery": float(data.mean()) if len(data) else None,
            "paired_bootstrap_95": interval,
        },
    }


def aggregate(counts):
    return {k: summary(v) for k, v in counts.items()}
