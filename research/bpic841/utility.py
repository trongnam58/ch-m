"""E4. Measure disclosure utility on the exact operator cohort, without human labels."""

import json
from collections import Counter
from dataclasses import replace

from v5.graph import key
from v55.policy import assess
from v60.policy import Grant
from v80.core import STABLE
from v84.cqe import choose
from v84.evidence import Limit, paths
from v84.grading import inspect_packet
from v84.legal import scope
from v84.robustness import DRAWS, RATES, SEEDS, paired
from v84.service import Audience, Ledger, Scenario, Session, Snapshot, menu

METHODS = ("fixed", "legacy", "alternative")
CONTROLS = METHODS[:-1]
FOCUS = 50


def audience(cid, rules, visible):
    grant = Grant(cid, "auditor", "audit", True, False, False, visible)
    return Audience("P000", grant, "permitted", rules, rules)


def masks(graph, cid, seed):
    ranked = {
        eid: int(key("bpic84-mask", str(seed), cid, eid), 16) % 4
        for eid in graph.ids
        if eid
    }
    for rate in RATES:
        yield rate, frozenset(k for k, bucket in ranked.items() if bucket < rate // 25)


def check_reply(snap, viewer, code, response, groups):
    # Independent field and ID reconstruction. Technical support is checked
    # against the method's obligations, never treated as a human gold label.
    label = {"status": snap.case.record["decisions"][code], "kind": "status"}
    errors = inspect_packet(
        snap, viewer, code, "explain", response, label, (), False, 1
    )
    if errors or response["kind"] not in {"exact", "status"}:
        raise ValueError("Unsafe technical packet or changed decision")
    if response["kind"] == "status":
        return 0
    aliases = {f"E{i}": eid for i, eid in enumerate(sorted(viewer.grant.events), 1)}
    selected = {aliases[row["ref"]] for row in response["evidence"]}
    used = set()
    if not groups:
        raise ValueError("Unexpected proof without obligations")
    for group in groups:
        satisfied = [p for p in group if p and set(p) <= selected]
        if not satisfied:
            raise ValueError("Incomplete public proof")
        for proof in satisfied:
            used.update(proof)
    if selected != used:
        raise ValueError("Extraneous evidence")
    return len(selected)


def role_checks(world, viewer, codes, expected, decisions):
    """Exercise the actual API once per case and role at 50%, seed 0."""
    result = {}
    for name, changes, kind in (
        ("auditor", {}, None),
        ("reviewer", {"role": "reviewer", "purpose": "reconcile"}, "status"),
        ("operator", {"role": "operator", "purpose": "status"}, "status"),
        ("revoked", {"revoked": True}, "withheld"),
        ("prior_actor", {"acted": True}, "withheld"),
        ("unassigned", {"assigned": False}, "withheld"),
        ("wrong_purpose", {"purpose": "status"}, "withheld"),
    ):
        db = Ledger()
        a = replace(viewer, grant=replace(viewer.grant, **changes))
        counts = Counter()
        try:
            session = Session([world], a, db)
            for code in codes:
                reply = session.ask(code)
                if kind == "withheld":
                    valid = reply == {"kind": "withheld"}
                elif kind == "status":
                    status = {
                        "kind": "status",
                        "rule": code,
                        "technical_only": True,
                        "policy": scope(code),
                        "status": decisions[code],
                    }
                    valid = reply == status
                else:
                    valid = reply == expected[code]
                if not valid:
                    raise ValueError("API response violates the assigned role")
                counts[reply["kind"]] += 1
        finally:
            db.close()
        result[name] = counts
    return result


def verified_case(cid, rows, operator):
    world = Scenario(rows)
    snap = Snapshot(world)
    decisions = snap.case.record["decisions"]
    if (
        snap.case.graph.case != cid
        or operator["revision"] != snap.case.graph.revision
        or operator["event_count"] != len(rows)
        or operator["decisions"] != decisions
        or len(decisions) != 22
    ):
        raise ValueError("E4 case, revision or technical decisions changed")
    return world, snap, decisions


def compare(snap, a, code, groups):
    results = {}
    for method in METHODS:
        try:
            options = menu(snap, a, code, strategy=method)
        except Limit:
            results[method] = (None, {"kind": "withheld"})
            continue
        reply = json.loads(choose([options], [None], "permitted")[0])
        size = check_reply(snap, a, code, reply, groups[method])
        results[method] = (size, reply)
    return results


def record(count, results):
    count["attempts"] += 1
    for method, (size, _) in results.items():
        count[method + "_limits"] += int(size is None)
    if any(size is None for size, _ in results.values()):
        count["limits"] += 1
        return
    count["compared"] += 1
    count["limits"] += 0
    for method, (size, _) in results.items():
        count[method] += int(size > 0)
        count[method + "_status"] += int(size == 0)
        count[method + "_events"] += size
    for control in CONTROLS:
        delta = int(bool(results["alternative"][0])) - int(bool(results[control][0]))
        count["gain_" + control] += int(delta > 0)
        count["loss_" + control] += int(delta < 0)


def filtered(count, rows, visible, decisions):
    subset = [r for r in rows if r.get("EventID") in visible]
    states = assess(subset, queue=False)["decisions"] if subset else {}
    if subset and states.keys() != decisions.keys():
        raise ValueError("Filtered comparator lost rules")
    count["filter_compared"] += len(states)
    count["filter_unavailable"] += len(decisions) - len(states)
    count["filter_changed"] += sum(states[k] != decisions[k] for k in states)


def aggregate(entries):
    total = Counter()
    for row in entries:
        total.update(row)
    return total


def evaluate(logs, operators):
    if not logs:
        raise ValueError("Empty cohort")
    index = {}
    for row in operators:
        if row["case_key"] in index:
            raise ValueError("Repeated operator record")
        index[row["case_key"]] = row
    if set(index) != {key(k) for k in logs} or len(index) != len(logs):
        raise ValueError("Different operator cohort")
    totals = {r: {s: Counter() for s in SEEDS} for r in RATES}
    by_rule = {r: {} for r in RATES}
    clusters = {r: [] for r in RATES}
    roles = {}
    stable = 0
    for cid, rows in sorted(logs.items()):
        world, snap, decisions = verified_case(cid, rows, index[key(cid)])
        rules = frozenset(decisions)
        codes = sorted(k for k in rules if decisions[k] in STABLE)
        stable += len(codes)
        groups = {}
        for code in codes:
            full = paths(snap.case, code)
            groups[code] = {
                "fixed": full,
                "alternative": full,
                "legacy": snap.case.paths(code),
            }
        local = {r: Counter() for r in RATES}
        for seed in SEEDS:
            for rate, visible in masks(snap.case.graph, cid, seed):
                a = audience(cid, rules, visible)
                count = totals[rate][seed]
                filtered(count, rows, visible, decisions)
                expected = {}
                for code in codes:
                    results = compare(snap, a, code, groups[code])
                    expected[code] = results["alternative"][1]
                    stats = Counter()
                    record(stats, results)
                    by_rule[rate].setdefault(code, Counter()).update(stats)
                    local[rate].update(stats)
                    count.update(stats)
                if rate == FOCUS and seed == SEEDS[0] and codes:
                    trial = role_checks(world, a, codes, expected, decisions)
                    for name, counts in trial.items():
                        roles.setdefault(name, Counter()).update(counts)
        for r in RATES:
            clusters[r].append(local[r])
    report = {}
    for rate, runs in totals.items():
        total = aggregate(runs.values())
        if (
            total["attempts"] != len(SEEDS) * stable
            or total["limits"] + total["compared"] != total["attempts"]
            or total["filter_compared"] + total["filter_unavailable"]
            != len(logs) * 22 * len(SEEDS)
            or any(
                total[m] + total[m + "_status"] != total["compared"] for m in METHODS
            )
            or any(
                total["gain_" + c] - total["loss_" + c]
                != total["alternative"] - total[c]
                for c in CONTROLS
            )
            or aggregate(by_rule[rate].values())
            != Counter({k: v for k, v in total.items() if not k.startswith("filter_")})
        ):
            raise ValueError("Unpaired denominator")
        report[str(rate)] = {
            "totals": total,
            "per_seed": {str(k): v for k, v in runs.items()},
            "by_rule": by_rule[rate],
            "paired": {
                k: paired(
                    [
                        (app["compared"], app["alternative"] - app[k])
                        for app in clusters[rate]
                    ]
                )
                for k in CONTROLS
            },
        }
    return {
        "cases": len(logs),
        "stable": stable,
        "seeds": list(SEEDS),
        "bootstrap_draws": DRAWS,
        "roles": roles,
        "rates": report,
    }
