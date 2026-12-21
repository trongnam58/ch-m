"""Predeclared development stress tests, outside the frozen 9-task human pilot."""

import json
from collections import Counter
from dataclasses import replace
from itertools import product
from statistics import median
from time import perf_counter_ns

from v5.graph import key
from v52.release import load
from v60.policy import Grant
from v80.core import STABLE
from v82.samples import fixture, row

from . import benchmark as bm
from .cqe import encode, preserves
from .evidence import Limit
from .legal import Context, interpret, reach, typed_edges
from .service import Audience, Ledger, Scenario, Session, Snapshot, menu

RATES = (25, 50, 75)
SEEDS = tuple(range(10))
DRAWS = 2000


def extended():
    base = [e for e in fixture() if e["EventID"] != "cancel"]

    def alt(rows, eid, **values):
        return [dict(e, **values) if e["EventID"] == eid else e for e in rows]

    def make(name, one, two, questions, hidden=(), fields=("activity",)):
        f = bm._family(
            name, [Scenario(one, "yes"), Scenario(two, "no")], questions, hidden
        )
        return replace(f, viewer=replace(f.viewer, fields=frozenset(fields)))

    # Exposure through a structural ID, a masked private value or the lifecycle.
    for life in ("start", "suspend", "ate_abort"):
        variant = alt(base, "call", **{"lifecycle:transition": life})
        yield make("call_" + life, base, variant, [("R12", "explain")], ["call"])
    for cost in (0, 25):
        yield make(
            "cost_" + str(cost),
            base,
            alt(base, "o", MonthlyCost=cost),
            [("R21", "explain")],
            fields=("activity", "predicate"),
        )
    yield make(
        "lifecycle_field",
        base,
        alt(base, "o", **{"lifecycle:transition": "start"}),
        [("R21", "explain")],
        fields=("activity", "lifecycle"),
    )
    yield make(
        "zero_request",
        base,
        alt(base, "app", **{"case:RequestedAmount": 0}),
        [("R20", "explain")],
    )
    # Before/at/after a boundary, with the same or a different public proof.
    for days in (3, 14):
        for extra in (False, True):
            cases = []
            for late in (0, 1):
                event_list = [
                    row("o", "O_Create Offer", 1),
                    row("s", "O_Sent (mail and online)", 2, "o"),
                ]
                if extra:
                    event_list.extend(
                        [
                            row("o2", "O_Create Offer", 20),
                            row("s2", "O_Sent (mail and online)", 21, "o2"),
                        ]
                    )
                cases.append(
                    event_list + [row("end", "A_Cancelled", days * 1440 + 2 + late)]
                )
            yield make(f"time_{days}_{extra}", *cases, [("R15", "explain")])
    for count in (2, 4, 8):
        rows = [row("a", "A_Accepted", 1)] + [
            row(f"o{i}", "O_Create Offer", 3 + i) for i in range(count)
        ]
        yield make(
            f"choices_{count}", rows, [rows[0], *rows[2:]], [("R08", "explain")], ["o0"]
        )
    yield make(
        "swapped_send",
        base,
        alt(base, "s", OfferID="not_a_creation"),
        [("R15", "explain"), ("R12", "status")],
    )
    yield make(
        "two_anchors",
        base,
        base + [row("v2", "A_Validating", 11)],
        [("R12", "explain")],
    )
    # Three-way composition. All values are artificial and explicitly scoped.
    worlds = []
    for present, cost, amount in product((False, True), repeat=3):
        r = alt(base, "o", MonthlyCost=2 if cost else 0)
        r = alt(r, "app", **{"case:RequestedAmount": 117 if amount else 0})
        if not present:
            r = [e for e in r if e["EventID"] != "call"]
        worlds.append(Scenario(r, str(present ^ cost ^ amount)))
    for order in (("R12", "R20", "R21"), ("R21", "R12", "R20"), ("R20", "R21", "R12")):
        yield bm._family(
            "three_" + "_".join(order),
            worlds,
            [(k, "status" if k == "R20" else "explain") for k in order],
            ["call"],
        )
    c = Context("SYNTHETIC", "creditor", True, True, True, True, True)
    for i, change in enumerate(
        (
            {"party": "unknown"},
            {"article5": False},
            {"article5": None},
            {"consumer_request": None},
            {"immediate_form": None},
        )
    ):
        yield bm._family(
            f"scope_{i}",
            [Scenario(base, "A", c), Scenario(base, "B", replace(c, **change))],
            [("R21", "status"), ("R12", "explain")],
            context=True,
        )


def authorization():
    """Exercise actual session, including policy changes on one persistent ledger."""
    f = next(iter(bm.families()))
    world = replace(f.worlds[0], secret=None)
    a = replace(
        f.viewer,
        mode="permitted",
        status=frozenset({"R21"}),
        evidence=frozenset({"R21"}),
    )
    trials = []
    for name, changes, expected in (
        ("auditor", {}, "exact"),
        ("revoked", {"revoked": True}, "withheld"),
        ("unassigned", {"assigned": False}, "withheld"),
        ("prior_actor", {"acted": True}, "withheld"),
        ("reviewer", {"role": "reviewer", "purpose": "reconcile"}, "status"),
        ("operator", {"role": "operator", "purpose": "status"}, "status"),
        ("purpose_mismatch", {"purpose": "reconcile"}, "withheld"),
        ("wrong_case", {"case": "ANOTHER"}, "withheld"),
    ):
        trials.append((name, replace(a, grant=replace(a.grant, **changes)), expected))
    trials.extend(
        [
            ("expired", replace(a, valid_until=1), "withheld"),
            ("future", replace(a, valid_from=2**50), "withheld"),
            ("no_activity", replace(a, fields=frozenset()), "status"),
            ("no_evidence", replace(a, evidence=frozenset()), "status"),
        ]
    )
    results = {}
    for name, audience, expected in trials:
        db = Ledger()
        try:
            out = Session([world], audience, db).ask("R21")
            results[name] = out["kind"] == expected and (
                expected == "exact" or "evidence" not in out
            )
        finally:
            db.close()
    db = Ledger()
    try:
        before = Session([world], a, db).ask("R21")
        after = Session(
            [world], replace(a, grant=replace(a.grant, revoked=True)), db
        ).ask("R21")
        results["revocation_after_first_answer"] = before[
            "kind"
        ] == "exact" and after == {"kind": "withheld"}
    finally:
        db.close()
    return results


def history_replay(cases):
    """Compare offline strict/history choices with the real per-world API."""
    counts = Counter()
    for f in cases:
        for mode in ("strict", "history"):
            oracle = bm.sequence(f, mode)
            transcripts = []
            for i in range(len(f.worlds)):
                db = Ledger()
                try:
                    s = Session(
                        f.worlds[i:] + f.worlds[:i], replace(f.viewer, mode=mode), db
                    )
                    actual = [s.ask(*q) for q in f.queries]
                    counts["different"] += int(actual != oracle[i])
                    counts["runs"] += 1
                    transcripts.append(actual)
                finally:
                    db.close()
            for j in range(1, len(f.queries) + 1):
                observation = [encode(y[:j]) for y in transcripts]
                counts["prefixes"] += 1
                counts["lost"] += int(
                    not preserves(observation, [w.secret for w in f.worlds])
                )
                counts["strict_distinct"] += int(
                    mode == "strict" and len(set(observation)) > 1
                )
    return counts


def cross_references():
    """Independent expected pairs. Time one fresh retrieval, excluding KG parsing."""
    links = typed_edges()
    creditor = Context("SYNTHETIC", "creditor", True, True, True, True, True)
    tasks = []
    for root in ("Art5(1)", "Art5(6)"):
        base = {root, "Art5(1)"}
        tasks.extend(
            [
                ("control", root, None, links, "UNASSESSED", base),
                (
                    "outside",
                    root,
                    replace(creditor, article5=False),
                    links,
                    "OUTSIDE_PILOT",
                    base,
                ),
                (
                    "partial",
                    root,
                    replace(creditor, concluded=False, consumer_request=None),
                    links,
                    "DISTANCE_CONDITION_INACTIVE",
                    base | {"Art5", "Art7", "Art5(3)"},
                ),
            ]
        )
        for ctx, expected in bm.reference_items():
            refs = base
            if expected != "NEED_SCOPE":
                refs = refs | {"Art5", "Art7"}
                if expected not in ("EXEMPT_SUPPLIER", "NEED_PARTY"):
                    refs = refs | {"Art5(3)"}
            tasks.append(("linked", root, ctx, links, expected, refs))
        for edge in links:
            if edge[1] == "explains" and root == "Art5(1)":
                continue
            subset = tuple(e for e in links if e != edge)
            refs = {root} if edge[1] == "explains" else base
            tasks.append(
                ("missing_link", root, creditor, subset, "MISSING_REFERENCE", refs)
            )
    for root in ("Art8(1)", "Art14(1)"):
        tasks.append(("unrelated", root, creditor, links, "OUTSIDE_PILOT", {root}))
    results = {}
    for method in ("flat", "kg", "sql"):
        groups = {}
        times = []
        warm = []
        for group, root, ctx, graph, label, refs in tasks:
            samples = []
            for _ in range(5):
                start = perf_counter_ns()
                reached = reach(root, graph, method)
                samples.append(perf_counter_ns() - start)
            times.append(median(samples))
            if method == "sql":
                import sqlite3
                from contextlib import closing

                from .legal import prepare_sql, reach_sql

                with closing(sqlite3.connect(":memory:")) as db:
                    prepare_sql(db, graph)
                    if reach_sql(db, root) != reached:
                        raise ValueError("SQL drift")
                    warm_samples = []
                    for _ in range(5):
                        start = perf_counter_ns()
                        reach_sql(db, root)
                        warm_samples.append(perf_counter_ns() - start)
                    warm.append(median(warm_samples))
            else:
                warm.append(median(samples[1:]))
            item = interpret(root, ctx, reached)
            count = groups.setdefault(group, Counter(n=0, matched=0))
            count["n"] += 1
            count["matched"] += int(
                item == {"follow_up": label, "sources": sorted(refs)}
            )
        results[method] = {
            "groups": groups,
            "n": len(tasks),
            "matched": sum(g["matched"] for g in groups.values()),
            "median_retrieval_ns": median(times),
            "median_prepared_ns": median(warm),
        }
    return results


def paired(cases, draws=DRAWS):
    """Resample original cases. Each row carries all masks and rule judgments."""
    import numpy as np

    a = np.array(cases, dtype=float)
    rng = np.random.default_rng(8401)
    totals = a.sum(axis=0)
    if totals[0] == 0:
        return {"delta": None, "ci95": None, "valid_draws": 0}
    sums = a[rng.integers(0, len(a), size=(draws, len(a)))].sum(axis=1)
    valid = sums[sums[:, 0] > 0]
    return {
        "delta": float(totals[1] / totals[0]),
        "ci95": np.quantile(valid[:, 1] / valid[:, 0], [0.025, 0.975]).tolist()
        if len(valid)
        else None,
        "valid_draws": len(valid),
    }


def masks(seeds=SEEDS):
    """Measure conditional disclosure utility on dev only. No labels are loaded."""
    logs, _ = load("dev", False)
    totals = {rate: {seed: Counter() for seed in seeds} for rate in RATES}
    clusters = {rate: [] for rate in RATES}
    ns = Counter()
    calls = Counter()
    for cid, rows in sorted(logs.items()):
        snap = Snapshot(Scenario(rows))
        graph = snap.case.graph
        rules = frozenset(graph.rules)
        codes = sorted(k for k in rules if snap.case.record["decisions"][k] in STABLE)
        local = {r: Counter() for r in RATES}
        for seed in seeds:
            ranked = {
                eid: int(key("bpic84-mask", str(seed), cid, eid), 16) % 4
                for eid in graph.ids
                if eid
            }
            for rate in RATES:
                visible = frozenset(
                    k for k, bucket in ranked.items() if bucket < rate // 25
                )
                a = Audience(
                    "P000",
                    Grant(cid, "auditor", "audit", True, False, False, visible),
                    "permitted",
                    rules,
                    rules,
                )
                count = totals[rate][seed]
                for code in codes:
                    count["attempts"] += 1
                    try:
                        options = {}
                        for strategy in ("fixed", "legacy", "alternative"):
                            start = perf_counter_ns()
                            options[strategy] = menu(snap, a, code, strategy=strategy)
                            ns[strategy] += perf_counter_ns() - start
                            calls[strategy] += 1
                    except Limit:
                        count["limits"] += 1
                        continue
                    count["compared"] += 1
                    local[rate]["n"] += 1
                    for method, result in options.items():
                        count[method] += int(bool(result.exact))
                        count[method + "_events"] += len(
                            json.loads(bm._best(result)).get("evidence", [])
                        )
                    for control in ("fixed", "legacy"):
                        delta = int(bool(options["alternative"].exact)) - int(
                            bool(options[control].exact)
                        )
                        count["gain_" + control] += int(delta > 0)
                        count["loss_" + control] += int(delta < 0)
                        local[rate][control] += delta
        for r in RATES:
            clusters[r].append(local[r])
    report = {}
    for rate, runs in totals.items():
        aggregate = Counter()
        for c in runs.values():
            aggregate.update(c)
        report[str(rate)] = {
            "totals": aggregate,
            "per_seed": runs,
            "paired": {
                k: paired([(app["n"], app[k]) for app in clusters[rate]])
                for k in ("fixed", "legacy")
            },
        }
    return {
        "cases": len(logs),
        "seeds": list(seeds),
        "bootstrap_draws": DRAWS,
        "mean_menu_ns": {k: round(ns[k] / calls[k]) for k in calls},
        "rates": report,
    }


def extended_benchmark():
    cases = list(extended())
    auth = authorization()
    legal = cross_references()
    history = history_replay(cases)
    privacy = bm.stress(cases)
    if not all(auth.values()) or any(
        legal[m]["n"] != legal[m]["matched"] for m in ("kg", "sql")
    ):
        raise ValueError("Authorization or reference invariant failed")
    if any(history[k] for k in ("different", "lost", "strict_distinct")):
        raise ValueError("Transcript replay failed")
    for mode in ("strict", "history"):
        if any(
            privacy["methods"][mode][k]
            for k in ("wrong_status", "unsupported_exact", "secret_lost")
        ):
            raise ValueError("Unsafe output")
    return {"privacy": privacy, "references": legal, "api": history, "grants": auth}
