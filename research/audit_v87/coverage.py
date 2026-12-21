"""Audit label coverage, triage and the optimistic evidence scenario on frozen dev."""

import json
from collections import Counter, defaultdict

from v5.graph import key
from v55 import policy
from v83 import release
from v85 import baseline, controls
from v86 import planning
from v87 import __main__ as app
from v87 import evidence, workflow
from v87.integrity import BINARY


def measure(logs, data):
    raw = workflow.audit_batch(logs, now=1)
    work = {key(cid): r["work"] for cid, r in raw.items()}
    # Same hypothetical conditions as study.simulate, isolated from runtime.
    after = {}
    duplicates = Counter()
    all_requests = Counter()
    for cid, r in raw.items():
        docs = tuple(
            evidence.Receipt(q, "what-if", str(i), 0, 2)
            for i, q in enumerate(r["checked"]["requests"])
            if q.kind != "positive_candidate_inventory"
        )
        after[cid] = workflow.inspect(
            logs[cid], now=1, receipts=docs, trusted=docs.__contains__
        )
        all_requests.update(q.request.kind for q in docs)
        duplicates["repeated_call_cases"] += int(
            sum(q.request.rule == "R12" for q in docs) > 1
        )
    gold = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    totals = Counter()
    rules = defaultdict(Counter)
    proof = Counter()
    reasons = Counter()
    exposure = Counter()
    by_budget = {}
    refs = Counter()
    inputs = Counter()
    no_action = Counter()
    for cid, r in raw.items():
        a = after[cid]
        g = gold[key(cid)]
        flags = r["work"]["flags"]
        missing = [k for k, v in g.items() if v == policy.NO]
        totals["cases_any_ref_no"] += int(bool(missing))
        totals["cases_flagged"] += int(bool(flags))
        totals["cases_auto_no"] += int(policy.NO in r["decisions"].values())
        totals["flags"] += len(flags)
        totals["manual_after"] += int(bool(a["entries"]))
        counts = Counter()
        for rule, field in (("R20", "case:RequestedAmount"), ("R17", "CreditScore")):
            if g[rule] == policy.NO:
                paths = r["case"].record["details"][rule]["citations"]
                amounts = [r["case"].index[p[-1]].values.get(field) for p in paths if p]
                inputs[rule + "_zero"] += int(
                    bool(amounts) and all(x == 0 for x in amounts)
                )
                inputs[rule + "_requestable"] += int(
                    any(q.rule == rule for q in r["checked"]["requests"])
                )
        for rule in r["monetary"]:
            for path in r["case"].record["details"][rule]["citations"]:
                if not path:
                    continue
                props = r["case"].index[path[-1]].values
                inputs["targets"] += 1
                inputs["missing_all_three"] += int(
                    not any(
                        props.get(k)
                        for k in (
                            "currency",
                            "Currency",
                            "case:Currency",
                            "source",
                            "version",
                        )
                    )
                )
        for plan in (("R20", "R21"), ("R14", "R20", "R21")):
            if (
                not a["exceptions"]
                and set(a["source_queue"]) <= set(plan)
                and all(
                    a["monetary"][k]["state"] == "source_required"
                    for k in a["source_queue"]
                )
            ):
                no_action["+".join(plan) + "_empty"] += 1
                no_action["+".join(plan) + "_empty_with_counterexample"] += int(
                    policy.NO in a["decisions"].values()
                )
                no_action["+".join(plan) + "_empty_only_positive_or_off"] += int(
                    set(a["decisions"].values()) <= {policy.YES, "INACTIVE"}
                )
        for k, y in g.items():
            obs = r["decisions"][k]
            optimistic = a["decisions"][k]
            item = r["operator"]["rules"][k]
            refs[y] += 1
            proof[item["proof_status"]] += 1
            reasons.update(item["review_reasons"])
            totals["raw_certificates"] += int(item["technical_certificate"] is not None)
            totals["raw_false_flags"] += int(k in flags and y != policy.NO)
            totals["raw_missed_flags"] += int(k not in flags and y == policy.NO)
            totals["sql_not_agree"] += int(not item["sql_agrees"])
            if optimistic != obs:
                totals["changed"] += 1
                totals["stale_op"] += int(
                    a["operator"]["rules"][k]["decision"] != optimistic
                )
                totals["details_identical_to_unresolved"] += int(
                    a["checked"]["details"][k] == r["checked"]["details"][k]
                )
                if optimistic == policy.NO:
                    totals["after_no"] += 1
                    totals["after_no_in_work"] += int(k in a["exceptions"])
                    totals["after_no_in_flag_queue"] += int(k in a["work"]["flags"])
                    counts["new_no"] += 1
            if y in BINARY:
                counts["scorable"] += 1
                counts["raw"] += int(obs in BINARY)
                counts["after"] += int(optimistic in BINARY)
            states = {
                "scored": y in BINARY,
                "gold_no": y == policy.NO,
                "raw": obs in BINARY,
                "unknown": obs == policy.UNK,
                "screen": k in flags,
                "after": optimistic in BINARY,
                "after_no": optimistic == policy.NO,
                "source": k in r["source_queue"],
            }
            for name, val in states.items():
                rules[k][name] += int(val)
        for name, used in (("observed", r), ("combined", a)):
            inv = used["monetary"]
            closeable = all(v["state"] == "source_required" for v in inv.values())
            exposure[name + "_if_money_matches"] += int(closeable)
            free = closeable and not used["exceptions"]
            exposure[name + "_free"] += int(free)
            exposure[name + "_free_with_no"] += int(
                free and policy.NO in used["decisions"].values()
            )
            exposure[name + "_free_all_positive"] += int(
                free and policy.NO not in used["decisions"].values()
            )
        totals["cases_scored_all_after_with_no"] += int(
            counts["after"] == counts["scorable"] and counts["new_no"] > 0
        )
    for goal in ("flags", "cases"):
        for budget in (105, 210, 732):
            _, by_budget[goal + str(budget)] = planning.plan(
                work, budget=budget, goal=goal
            )
    return {
        "technical_reference": dict(refs),
        "inputs": dict(inputs),
        "by_plan": dict(no_action),
        "proof": dict(proof),
        "reasons": dict(reasons),
        "totals": dict(totals),
        "if_money": dict(exposure),
        "rule": dict(rules),
        "docs": dict(all_requests),
        "duplicates": dict(duplicates),
        "budgets": {
            k: {n: x for n, x in v.items() if n != "by_rule"}
            for k, v in by_budget.items()
        },
    }


if __name__ == "__main__":
    logs, data = baseline.inputs()
    stamp, _ = app.inputs_stamp(data)
    app.verify(app.folder(stamp), stamp)
    print(json.dumps(measure(logs, data), sort_keys=True))
