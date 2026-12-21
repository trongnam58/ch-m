"""Dev-only inventory of evidence prerequisites. No assertions are minted or stored."""

import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from v5.graph import CREATE, INCOMPLETE, ONLINE, SENT, key
from v55 import policy
from v83 import integration, release
from v85 import baseline, controls, review
from v86.evidence import call_window

from .probe import BINARY


def possible_window(case, task):
    """Hypothesis only. Identify candidate queries, never certify a missing call."""
    g = case.graph
    anchor = case.index.get(task["event"])
    if (
        task["source"] != "call_log"
        or task["action"] != "supplement"
        or not anchor
        or anchor.act != g.rules["R12"].b
        or g.issue(anchor)
        or not case.record["pending"]["R12"]["trace_flag"]
    ):
        return False
    floor = policy.call_floor(g, anchor)
    if floor is None or floor >= anchor.time:
        return False
    for e in g.events:
        if e.act in {SENT, ONLINE} and not policy.valid_dispatch(g, e):
            return False
        if e.act in {policy.APP, CREATE, anchor.act} and g.issue(e):
            return False
        if e.act == g.rules["R12"].a and (
            g.issue(e) not in (None, "missing_completion")
            or e.life not in INCOMPLETE | {"complete"}
            or (floor <= e.time <= anchor.time and e.life == "complete")
        ):
            return False
    return True


def frontier(inventory):
    """Optimistic matching conditional on independently validated provenance and values."""
    fields = sorted(integration.SOURCE_REGISTERS)
    results = {}
    for size in range(len(fields) + 1):
        for subset in combinations(fields, size):
            stats = Counter()
            costs = []
            for debt, stable, tasks, pending in inventory:
                handled = stable.intersection(subset)
                clear = bool(debt) and set(debt) <= handled
                stats.update(
                    source_checks_removed=len(handled),
                    cases_no_finance_debt=int(clear),
                    cases_no_finance_or_pending=int(clear and not pending),
                    fields_in_clear_cases=sum(debt.values()) if clear else 0,
                    remaining_lookups=tasks - len(handled),
                )
                costs.append(tasks - len(handled))
            for b in (105, 210, 240):
                stats[f"max_schedulable_at_{b}"] = sum(
                    sum(sorted(costs)[:i]) <= b for i in range(1, len(costs) + 1)
                )
            results["+".join(subset) or "none"] = stats
    return results


def run():
    logs, data = baseline.inputs()
    ops = {
        op["case_key"]: op
        for op in release.integration._json_lines(release.OUT / "dev/operator.jsonl")
    }
    refs = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    inv = []
    scenarios = defaultdict(Counter)
    counts = Counter()
    wait = defaultdict(Counter)
    for cid, rows in logs.items():
        op = ops[key(cid)]
        c = review.validate_case(rows, op)
        entries = review.tasks(c, op)
        groups = review.group_tasks(entries)
        debt = {}
        stable = set()
        target_events = set()
        for code, v in op["rules"].items():
            status = v["decision"]
            counts.update(
                scorable=int(refs[key(cid)][code] in BINARY),
                binary=int(status in BINARY),
                no_review_binary=int(status in BINARY and not v["review_reasons"]),
                technical_certificates=int(v["technical_certificate"] is not None),
            )
            if status == policy.UNK:
                wait[code][refs[key(cid)][code]] += 1
            for req in v["requests"]:
                if req["action"] != "verify_independent_source":
                    continue
                assert (
                    code not in debt and req["status"] == "blocked_missing_provenance"
                )
                debt[code] = len(req["targets"])
                counts.update(finance_pairs=1, targets=len(req["targets"]))
                for t in req["targets"]:
                    target_events.add(t["event"])
                    for name in ("currency", "version", "source"):
                        counts["missing_" + name] += int(t[name] is None)
                if status in BINARY and set(v["review_reasons"]) == {
                    "source_unverified"
                }:
                    stable.add(code)
                    counts["financial_with_stable_proof"] += int(bool(v["proof"]))
        counts.update(
            finance_events=len(target_events),
            finance_cases=int(bool(debt)),
            finance_waiting_cases=int(set(debt) != stable),
            pending_cases=int(bool(c.record["pending"])),
        )
        inv.append((debt, stable, len(groups), bool(c.record["pending"])))
        p = c.record["pending"].get("R12")
        if p:
            calls = c.graph.members(c.graph.rules["R12"].a)
            counts.update(
                r12_pending=1,
                call_tasks=sum(t["source"] == "call_log" for t in p["tasks"]),
                current_windows=sum(call_window(c, t) is not None for t in p["tasks"]),
                candidate_windows=sum(possible_window(c, t) for t in p["tasks"]),
                r12_current_window=int(
                    any(call_window(c, t) is not None for t in p["tasks"])
                ),
                r12_candidate_only=int(any(possible_window(c, t) for t in p["tasks"])),
                r12_schedule_start_abort=int(
                    Counter(
                        e.life for e in calls if e.life not in {"suspend", "resume"}
                    )
                    == Counter(("schedule", "start", "ate_abort"))
                ),
            )
        variants = review.counterfactual(rows, c)
        for name, codes in variants.items():
            counts[name] += sum(refs[key(cid)][k] in BINARY for k in codes)
        if p and any(possible_window(c, t) for t in p["tasks"]):
            assert "R12" not in variants["both"]
            calls_only = {"R12"}
        else:
            calls_only = set()
        pending = set(c.record["pending"])
        dispatch = {
            k
            for k, v in c.record["pending"].items()
            if any(t["source"] == "dispatch" for t in v["tasks"])
        }
        counts.update(dispatch_cases=bool(dispatch), dispatch_pairs=len(dispatch))
        variants.update(
            base=set(), calls=calls_only, both_calls=variants["both"] | calls_only
        )
        for name, solved in variants.items():
            labels = refs[key(cid)]
            # Sensitivity to hypothetical confirmations only. Keep ungraded R06
            # in the human backlog even if a simulated scope would resolve it.
            graded = {k for k in solved if labels[k] in BINARY}
            assert all(
                labels[k] == (policy.NO if k == "R12" else policy.YES) for k in graded
            )
            assigned = not bool(pending - graded)
            scenarios[name].update(
                additional_graded=len(graded),
                no_ungraded_or_unresolved=int(assigned),
                no_ungraded_or_unresolved_after_matching_three_registers=int(
                    assigned and set(debt) <= stable
                ),
                pending_if_ungraded_retained=len(pending - graded),
                no_graded_pending=int(
                    not {k for k in pending - graded if labels[k] in BINARY}
                ),
                cases_no_modeled_pending=int(not (pending - solved)),
                cases_no_modeled_pending_after_matching_three_registers=int(
                    not (pending - solved) and set(debt) <= stable
                ),
            )
    output = {
        "dev_cases": len(logs),
        "sensitivity": dict(scenarios),
        "counts": counts,
        "missing_by_rule": dict(wait),
        "optimistic_finance": frontier(inv),
    }
    Path(__file__).with_name("bottlenecks.json").write_text(
        json.dumps(output, sort_keys=True, indent=2) + "\n", encoding="utf8"
    )
    print(counts)
    print(output["optimistic_finance"])


if __name__ == "__main__":
    run()
