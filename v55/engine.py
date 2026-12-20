"""Blind inference, frozen paired baselines and stress on affected cases only."""

import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext

import numpy as np

from src.loan_v3 import common as c
from v5.graph import ACCEPT, Graph, check_link, encode, key
from v40.provenance import trace
from v52.controls import NO, OFF, YES, visible
from v53 import policy as prior
from v53.benchmark import PRIMARY
from v54.engine import csv_file, make_views

from . import faults, planner, policy

CLAIMS = {YES, NO}
DRAWS = 2000
SEED = 5507
OPTIONS = (
    "observed",
    "corroboration_simulation",
    "scope_simulation",
    "joint_simulation",
)


def simulate(rows, initial):
    """Only an upper-bound sensitivity analysis on the clean view. No oracle edits."""
    g = Graph.build(visible(rows), key("blind-view"))
    blocked, _ = policy.reconcile(g, None)
    links = {
        e.eid: e.owner
        for e in g.members(ACCEPT)
        if e.owner
        and e.owner not in blocked
        and not check_link(g, e, e.owner, confirm=True)
    }
    out = {"observed": initial}
    for name, scope, confirm in [
        (OPTIONS[1], False, True),
        (OPTIONS[2], True, False),
        (OPTIONS[3], True, True),
    ]:
        out[name] = policy.assess(
            rows,
            certified=policy.CERTIFIABLE if scope else (),
            links=links if confirm else {},
            queue=False,
        )["decisions"]
    return out


def infer(job):
    rows, kind = job
    clean = kind == "clean"
    rec = policy.assess(rows, queue=clean)
    old = prior.assess(rows)["decisions"] if kind == "extra" else None
    paths = {
        k: key(d["citations"])
        for k, d in rec["details"].items()
        if rec["decisions"][k] in CLAIMS
    }
    return (
        rec["decisions"],
        paths,
        old,
        rec if clean else None,
        simulate(rows, rec["decisions"]) if clean else None,
    )


def metric(truth, pred, counts, clean=None, paths=None, original=None):
    if pred.keys() != truth.keys():
        raise ValueError("Incomplete decisions")
    counts["cases"] += 1
    for k, y in truth.items():
        p = pred[k]
        if y not in CLAIMS:
            counts["unscored_claims"] += p in CLAIMS
            continue
        counts["determinate"] += 1
        counts["V"] += y == NO
        counts["S"] += y == YES
        counts["false_compliance"] += y == NO and p == YES
        counts["false_flags"] += y == YES and p == NO
        counts["detected"] += y == NO and p == NO
        counts["inactive"] += p == OFF
        counts["conflicts"] += p == "CONFLICT"
        counts["decisions"] += p in CLAIMS
        counts["wrong"] += p in CLAIMS and p != y
        if clean is not None and p == y and clean[k] == y:
            counts["both_correct"] += 1
            counts["citation_changed"] += paths[k] != original[k]


COUNT_FIELDS = (
    "cases",
    "determinate",
    "decisions",
    "wrong",
    "V",
    "S",
    "detected",
    "false_compliance",
    "false_flags",
    "inactive",
    "conflicts",
    "unscored_claims",
    "both_correct",
    "citation_changed",
)


def rates(counts):
    out = {k: counts[k] for k in COUNT_FIELDS}
    for k, a, b in [
        ("coverage", "decisions", "determinate"),
        ("selective_error", "wrong", "decisions"),
        ("violation_recall", "detected", "V"),
        ("false_compliance_rate", "false_compliance", "V"),
        ("false_alarm_rate", "false_flags", "S"),
        ("citation_change_rate", "citation_changed", "both_correct"),
    ]:
        out[k] = counts[a] / counts[b] if counts[b] else None
    return out


def paired(clusters):
    """Percentile intervals with paired resampling of complete application clusters."""
    result = {}
    for scope, cases in sorted(clusters.items()):
        count = len(cases)
        data = np.asarray(
            [
                [
                    [
                        cases[cid][m][k]
                        for k in (
                            "determinate",
                            "decisions",
                            "wrong",
                            "V",
                            "detected",
                            "false_compliance",
                        )
                    ]
                    for m in ("v54", "v55")
                ]
                for cid in sorted(cases)
            ],
            dtype=float,
        )
        w = np.random.default_rng(SEED).multinomial(
            count, [1 / count] * count, size=DRAWS
        )
        totals = (w @ data.reshape(count, -1)).reshape(DRAWS, 2, 6)
        entry = {"cases": count}
        for field, a, b in (
            ("coverage", 1, 0),
            ("selective_error", 2, 1),
            ("violation_recall", 4, 3),
            ("false_compliance_rate", 5, 3),
        ):
            valid = (totals[:, :, b] > 0).all(axis=1)
            sample = totals[valid, :, a] / totals[valid, :, b]
            point = data.sum(axis=0)
            both = bool((point[:, b] > 0).all())
            entry[field] = {
                "delta": float(point[1, a] / point[1, b] - point[0, a] / point[0, b])
                if both
                else None,
                "valid_draws": int(valid.sum()),
                "ci95": np.quantile(
                    sample[:, 1] - sample[:, 0], [0.025, 0.975]
                ).tolist()
                if len(sample)
                else None,
            }
        result[scope] = entry
    return result


def load_ledger(folder):
    primary, selected = {}, {}
    labels = None
    with (folder / "ledger.jsonl").open("rb") as stream:
        for line in stream:
            row = json.loads(line)
            if "view" in row:
                primary[row["view"]] = row["predictions"][PRIMARY]
            else:
                name = row["scenario"]
                selected[name] = dict(row["selected"])
                if name == "clean":
                    labels = row["reference"]
    if not labels or labels.keys() != selected["clean"].keys():
        raise ValueError("Invalid technical reference")
    return primary, selected, labels


def scenarios(logs, split):
    for name, chosen in make_views(logs, split):
        yield name, chosen, None, False
    for name, chosen, eligible in faults.grid(logs, split == "smoke"):
        fault = name.split("/")[0]
        if fault in faults.DOCUMENTS:
            yield name, chosen, eligible, True
            continue
        views = {}
        for cid, target in chosen.items():
            data = faults.mutate(logs[cid], fault, target)
            views[c.key(cid)] = (c.key(cid, trace(data)), visible(data))
        yield name, views, eligible, False


def _document(job):
    return faults.challenge(*job)


def records(path, rows):
    with path.open("xb") as stream:
        for row in rows:
            stream.write(encode(row).encode() + b"\n")


def run(dest, logs, split, baseline, workers):
    old, selected, labels = load_ledger(baseline)
    cache, challenge_cache, clean, proofs = {}, {}, {}, {}
    route, ledger, table, docs = [], [], [], []
    by_rule, totals, probes = (
        defaultdict(Counter),
        defaultdict(Counter),
        defaultdict(Counter),
    )
    curves = defaultdict(Counter)
    clusters = defaultdict(lambda: defaultdict(lambda: defaultdict(Counter)))
    n = 0
    seen = set()
    with (
        ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    ) as pool:

        def call(fn, items):
            return pool.map(fn, items, chunksize=4) if pool else map(fn, items)

        for n, (name, chosen, eligible, documents) in enumerate(
            scenarios(logs, split), 1
        ):
            if name in seen:
                raise ValueError("Repeated scenario")
            seen.add(name)
            fault = name.split("/")[0]
            if documents:
                indices = [(fault, cid, t) for cid, t in chosen.items()]
                todo = [i for i in indices if i not in challenge_cache]
                jobs = [(logs[cid], f, t) for f, cid, t in todo]
                challenge_cache.update(zip(todo, call(_document, jobs), strict=True))
                count = Counter(challenge_cache[i] for i in indices)
                docs.append(
                    {
                        "scenario": name,
                        "eligible": eligible,
                        "tested": len(indices),
                        **{
                            k: count[k]
                            for k in (
                                "correct_rejection",
                                "unexpected_acceptance",
                                "both_resolved",
                                "both_cited_still_pending",
                                "no_matching_anchor",
                                "no_open_pair",
                                "uncited",
                                "other_rejection",
                            )
                        },
                    }
                )
                if sum(list(docs[-1].values())[3:]) != len(indices):
                    raise ValueError("Unexpected evidence outcome")
                continue
            kind = (
                "clean"
                if name == "clean"
                else "legacy"
                if eligible is None
                else "extra"
            )
            if kind != "extra" and selected[name] != {
                cid: uid for cid, (uid, _) in chosen.items()
            }:
                raise ValueError("Mismatched baseline views")
            todo = {
                uid: (rows, kind) for uid, rows in chosen.values() if uid not in cache
            }
            for uid, (new, paths, previous, rec, whatif) in zip(
                todo, call(infer, todo.values()), strict=True
            ):
                prior_answer = old[uid] if kind != "extra" else previous
                cache[uid] = new, paths, prior_answer
                if kind == "clean":
                    proofs[uid] = (rec, whatif)
            scores = {"v54": Counter(), "v55": Counter()}
            for cid, (uid, _) in chosen.items():
                new, paths, previous = cache[uid]
                truth = labels[cid]
                section = {
                    "clean": "clean",
                    "legacy": "legacy_stress",
                    "extra": "extended_stress",
                }[kind]
                for threshold, excluded in RISK:
                    masked = {
                        k: ("UNKNOWN" if k in excluded and p in CLAIMS else p)
                        for k, p in new.items()
                    }
                    metric(truth, masked, curves[section, threshold])
                if kind == "clean":
                    rec, whatif = proofs.pop(uid)
                    clean[cid] = new, paths
                    ledger.append(
                        {
                            "case_key": cid,
                            "view_key": uid,
                            "decisions": new,
                            "details": rec["details"],
                            "event_index": rec["event_index"],
                            "legal_verdict": None,
                        }
                    )
                    route.extend(
                        dict(p, case_key=cid, view_key=uid)
                        for p in rec["pending"].values()
                    )
                    for group, d in whatif.items():
                        metric(truth, d, probes[group])
                        for k in d:
                            if (
                                new[k] not in CLAIMS
                                and d[k] in CLAIMS
                                and truth[k] in CLAIMS
                            ):
                                probes[group]["recoverable_if_certified"] += int(
                                    d[k] == truth[k]
                                )
                for method, answer in (("v54", previous), ("v55", new)):
                    before, original = clean[cid]
                    metric(
                        truth,
                        answer,
                        scores[method],
                        before if method == "v55" and kind != "clean" else None,
                        paths,
                        original,
                    )
                    metric(truth, answer, clusters[section][cid][method])
                    if kind == "clean":
                        for k, y in truth.items():
                            metric({k: y}, {k: answer[k]}, by_rule[method, k])
            for method, counts in scores.items():
                for scope in (
                    [fault, "legacy_stress" if kind == "legacy" else "extended_stress"]
                    if kind != "clean"
                    else ["clean"]
                ):
                    totals[scope, method].update(counts)
                table.append(
                    {
                        "scenario": name,
                        "method": method,
                        "eligible_cases_extra": eligible,
                        **rates(counts),
                    }
                )
            if n in (1, 10, 136, 271) or n % 40 == 0:
                print("v5.5", n, "scenarios,", len(cache), "views", flush=True)
    if (
        n != (19 if split == "smoke" else 271)
        or not selected.keys() <= seen
        or not old.keys() <= cache.keys()
    ):
        raise ValueError("Incomplete paired benchmark")
    summary = [
        {"scope": g, "method": m, **rates(v)} for (g, m), v in sorted(totals.items())
    ]
    rules = [
        {"method": m, "rule": k, **rates(v)} for (m, k), v in sorted(by_rule.items())
    ]
    simulations = [
        {
            "assumption": g,
            **rates(probes[g]),
            "recoverable_if_certified": probes[g]["recoverable_if_certified"],
        }
        for g in OPTIONS
    ]
    queue, meta = planner.schedule(route)
    signals = Counter(
        labels[row["case_key"]][row["rule"]] for row in queue if row["trace_flag"]
    )
    meta["trace_alerts"] = sum(signals.values())
    meta["trace_alerts_V"] = signals[NO]
    meta["trace_alerts_S"] = signals[YES]
    meta["trace_alerts_unscored"] = sum(signals.values()) - signals[YES] - signals[NO]
    (dest / "paired.json").write_bytes((encode(paired(clusters)) + "\n").encode())
    budgets = planner.budgets(queue, labels)
    records(dest / "queue.jsonl", queue)
    records(dest / "decisions.jsonl", ledger)
    for file, items in [
        ("scores", table),
        ("summary", summary),
        ("by_rule", rules),
        ("documents", docs),
        ("sensitivity", simulations),
        ("budget", budgets),
        (
            "risk",
            [{"scope": s, "policy": m, **rates(d)} for (s, m), d in curves.items()],
        ),
    ]:
        csv_file(dest / (file + ".csv"), list(items[0]), items)
    return (
        queue,
        {
            "scenarios": n,
            "views": len(cache),
            "document_scenarios": len(docs),
            "document_probes": len(challenge_cache),
            "summary": meta,
        },
        summary,
        simulations,
        docs,
    )


# Predeclared sensitivity to relying on mutable fields. No estimate of calibrated probability.
RISK = (
    ("default", frozenset()),
    ("require_score_and_amount_register", frozenset({"R14", "R17", "R20", "R21"})),
    (
        "require_all_attribute_registers",
        frozenset({"R13", "R14", "R17", "R18", "R19", "R20", "R21"}),
    ),
)
