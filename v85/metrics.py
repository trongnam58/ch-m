"""Prediction and grading are separate passes. Only aggregate diagnostics leave the runner."""

from collections import Counter, defaultdict
from math import ceil

from v5.graph import key
from v83 import release

from . import api, capacity, review

BINARY = {"SATISFIED", "VIOLATION"}


def infer(logs, replies):
    ops = {
        v["case_key"]: v
        for v in release.integration._json_lines(release.OUT / "dev/operator.jsonl")
    }
    if set(ops) != {key(cid) for cid in logs}:
        raise ValueError("Development operator set changed")
    table = {}
    queue = Counter()
    actions = defaultdict(Counter)
    kinds = Counter()
    used = Counter()
    for cid, rows in sorted(logs.items()):
        uid = key(cid)
        op = ops[uid]
        c = review.validate_case(rows, op)
        entries = review.tasks(c, op)
        groups = review.group_tasks(entries)
        potential = review.counterfactual(rows, c)
        queue.update(
            cases=1,
            raw_requests=len(entries),
            grouped_requests=len(groups),
            review_pairs=sum(bool(i["review_reasons"]) for i in op["rules"].values()),
            source_batches=len({t["source"] for t in entries}),
        )
        for entry in entries:
            actions[entry["source"]]["before"] += 1
        for group in groups.values():
            actions[group[0]["source"]]["after"] += 1
        for code, item in op["rules"].items():
            state = item["decision"]
            pair = review.projection(c, code)
            proposal = replies.get(pair, {}).get("proposal")
            model = proposal["status"] if proposal else "UNKNOWN"
            verified = review.verify_proposal(c, code, proposal) if proposal else None
            if verified and verified["decision"] != state:
                raise ValueError("A routing recommendation changed the decision")
            if pair:
                used["/".join(pair)] += 1
            if state not in BINARY and item["review_reasons"]:
                kinds.update(
                    pending=1, projected=int(bool(pair)), responses=int(bool(proposal))
                )
                if verified:
                    kinds.update(
                        verified_routes=int(bool(verified["source"])),
                        link_checks=int(verified["link_for_review"]),
                        model_deferrals=int(proposal["source"] == "defer"),
                        rejected_routes=int(
                            not verified["source"] and proposal["source"] != "defer"
                        ),
                        blocked_claims=int(verified["blocked_claim"]),
                    )
            reviewed = bool(item["review_reasons"])
            pending = state == "UNKNOWN"
            hint = bool(verified and verified["high"])
            trace = item["trace_status"]
            lookups = {x["task"] for x in entries if x["code"] == code}
            high_tasks = {
                x["task"]
                for x in entries
                if x["code"] == code and hint and x["source"] == verified["source"]
            }
            table[uid, code] = {
                "lookups": lookups,
                "high_tasks": high_tasks,
                "rule": code,
                "case": uid,
                "review": reviewed,
                "pending": pending,
                "screen": item["screen"],
                "hint": hint,
                "answered": bool(proposal),
                "model": model,
                "recovery": {
                    name: code in values for name, values in potential.items()
                },
                "claims": {
                    "B4_symbolic": state,
                    "B6_grouped": state,
                    "B7_direct": model if pending else state,
                    "B8_verified": verified["decision"] if verified else state,
                    "shadow_agreement": model if pending and model == trace else state,
                    "trace_only": trace,
                },
            }
    return table, {
        "queue": dict(queue),
        "sources": dict(actions),
        "routing": dict(kinds),
        "used_patterns": dict(used),
        "api": api.usage(replies),
    }


def rate(n, d):
    return n / d if d else None


def selective(rows, truth, name):
    scored = claims = wrong = outside = missed = tp = fp = positives = 0
    for pair, row in rows.items():
        value = row["claims"][name]
        actual = truth[pair]
        if actual not in BINARY:
            outside += int(value in BINARY)
            continue
        scored += 1
        positives += int(actual == "VIOLATION")
        if value in BINARY:
            claims += 1
            wrong += int(value != actual)
            missed += int(value == "SATISFIED" and actual == "VIOLATION")
            tp += int(value == actual == "VIOLATION")
            fp += int(value == "VIOLATION" and actual != "VIOLATION")
    return {
        "pairs": len(rows),
        "scorable": scored,
        "decisions": claims,
        "wrong": wrong,
        "coverage": rate(claims, scored),
        "selective_risk": rate(wrong, claims),
        "false_compliance": missed,
        "unscored_claims": outside,
        "tp": tp,
        "fp": fp,
        "fn": positives - tp,
        "violation_f1": rate(2 * tp, positives + tp + fp),
    }


def budgets(table, truth):
    cases = defaultdict(list)
    for p, row in table.items():
        if row["review"]:
            cases[p[0]].append(p)
    pos = {p for p, t in truth.items() if t == "VIOLATION"}
    result = {}
    # Rank before scoring. Tie-breaks and capacity are identical across policies.
    for policy in ("no_priority", "B6_grouped", "B8_verified", "model_first"):

        def order(uid, policy=policy):
            items = cases[uid]
            flags = (
                sum(table[x]["screen"] for x in items) if policy != "no_priority" else 0
            )
            high = (
                sum(table[x]["hint"] for x in items)
                if policy in {"B8_verified", "model_first"}
                else 0
            )
            if policy == "model_first":
                return -high, -flags, key("BPIC85-order", uid)
            return -flags, -high, key("BPIC85-order", uid)

        ranked = sorted(cases, key=order)
        result[policy] = {}
        for pct in (10, 20, 30, 50, 100):
            selected = ranked[: ceil(len(ranked) * pct / 100)]
            seen = {p for c in selected for p in cases[c]}
            result[policy][str(pct)] = {
                "cases": len(selected),
                "pairs": len(seen),
                "positives": len(pos),
                "reached": len(pos & seen),
                "recall": rate(len(pos & seen), len(pos)),
            }
    return result


def grade(table, details, reference):
    truth = {(c, k): s for c, v in reference.items() for k, s in v.items()}
    if set(table) != set(truth):
        raise ValueError("Unmatched grading pairs")
    eligible = {p: r for p, r in table.items() if r["pending"] and truth[p] in BINARY}
    n = len(eligible)
    estimates = {}
    for kind in ("scope_only", "link_only", "both"):
        subset = [p for p, r in eligible.items() if r["recovery"][kind]]
        estimates[kind] = {
            "additional_if_confirmed": len(subset),
            "of_eligible": n,
            "of_all_pending": sum(int(row["recovery"][kind]) for row in table.values()),
            "by_rule": dict(Counter(k for _, k in subset)),
        }
    methods = {
        m: selective(table, truth, m) for m in next(iter(table.values()))["claims"]
    }
    ranking = budgets(table, truth)
    if not details["routing"].get("responses"):
        for method in ("B8_verified", "model_first"):
            ranking.pop(method)
        for m in ("B7_direct", "shadow_agreement", "B8_verified"):
            methods[m] = None
    raw = {p: r for p, r in table.items() if r["answered"]}
    return {
        **details,
        "technical_reference_only": True,
        "methods": methods,
        "counterfactual_only": estimates,
        "rank": ranking,
        "ties": capacity.tie_sensitivity(
            table, truth, cached=bool(details["routing"].get("responses"))
        ),
        "lookup_budget": capacity.measure(
            table, truth, cached=bool(details["routing"].get("responses"))
        ),
        "raw_model_on_pending": selective(raw, truth, "B7_direct") if raw else None,
        "real_human_time": None,
        "real_time_saved": None,
        "actual_billing": None,
    }


def execute(logs, upstream, replies):
    from .controls import references

    table, details = infer(logs, replies)
    legacy = release._paths("dev")[1]
    ref = references(legacy, upstream["stress"]["audit"]["ledger"])
    metrics = grade(table, details, ref)
    from .sensitivity import operating_points

    metrics["shadow_only"] = operating_points(legacy, ref)
    metrics["B5_frozen_neural"] = {
        k: values["B5_neural"] for k, values in metrics["shadow_only"].items()
    }
    metrics["B5_link_ranking"] = upstream["edges"]["groups"]["one_ambiguous"]
    if (
        metrics["queue"]["review_pairs"] != upstream["summary"]["stats"]["review"]
        or metrics["methods"]["B4_symbolic"]["decisions"]
        != upstream["summary"]["stats"]["decisive"]
        or metrics["B5_frozen_neural"]["common"]["pairs"]
        != upstream["stress"]["common"]["pairs"]
    ):
        raise ValueError("Different baseline or denominator")
    return metrics
