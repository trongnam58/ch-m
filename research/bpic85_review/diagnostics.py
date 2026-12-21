"""Local sensitivity analyses. Never issue attestations or update operator records."""

import json
from collections import Counter
from pathlib import Path

from v5.graph import LIFE, key
from v55 import policy
from v60.policy import Grant
from v82.samples import fixture
from v83 import integration, release
from v84.service import Audience
from v85 import baseline, controls, patterns, review

from . import schedule


def compare_views(kind):
    def view(value):
        rows = fixture()[:-2]
        if kind == "score":
            rows[1]["CreditScore"] = value
        elif kind == "lifecycle":
            rows[4][LIFE] = value
        c = review.Case(rows)
        cid = c.graph.case
        op = {"case_key": key(cid), **integration.evaluate_case(rows)}
        grant = Grant(
            cid, "auditor", "audit", True, False, False, frozenset(c.graph.ids)
        )
        codes = frozenset(c.graph.rules)
        audience = Audience("P000", grant, "permitted", codes, codes)
        cards = review.cards(rows, op, audience, now=1)
        assert cards and audience.fields == {"activity"}
        return op["decisions"], [json.dumps(card, sort_keys=True) for card in cards]

    a, b = (0, None) if kind == "score" else ("start", "suspend")
    d1, cards1 = view(a)
    d2, cards2 = view(b)
    assert view(a) == (d1, cards1)
    return {
        "same_decisions": d1 == d2,
        "same_card_multiset": sorted(cards1) == sorted(cards2),
        "same_visible_sequence": cards1 == cards2,
    }


def static_route(code, shape):
    """Use only the public catalogue and the same local verifier as the LLM."""
    if shape == "accepted_link_needs_confirmation":
        source = "link_register"
    elif code in {"R05", "R07", "R09", "R15", "R16"}:
        source = "dispatch"
    else:
        source = {
            "R12": "call_log",
            "R17": "credit_register",
            "R20": "application",
        }.get(code, "coverage")
    return {
        "status": "UNKNOWN",
        "source": source,
        "priority": "normal",
        "link": "recorded_acceptance" if source == "link_register" else "none",
    }


def sensitivity(logs, refs):
    ops = {
        v["case_key"]: v
        for v in release.integration._json_lines(release.OUT / "dev/operator.jsonl")
    }
    count, effects, pending_hist = Counter(), Counter(), Counter()
    routes = {p: patterns.checked(static_route(*p)) for p in patterns.patterns()}
    routing = Counter(catalogue_size=len(routes), valid=0, rejected=0, no_pattern=0)
    observed = set()
    for cid, rows in logs.items():
        uid = key(cid)
        op, ref = ops[uid], refs[uid]
        c = review.validate_case(rows, op)
        pending = c.record["pending"]
        tasks = review.tasks(c, op)
        pending_hist[len(review.group_tasks(tasks))] += 1
        needs_register = any(t["action"] == "verify_independent_source" for t in tasks)
        scopes, links, link03 = set(), {}, {}
        for k, v in pending.items():
            pattern = review.projection(c, k)
            if pattern:
                observed.add(pattern)
                match = review.verify_proposal(c, k, routes[pattern])
                routing["valid" if match["source"] else "rejected"] += 1
            else:
                routing["no_pattern"] += 1
            for task in v["tasks"]:
                if task["source"] == "coverage":
                    scopes.add(k)
                if edge := review.recorded_link(c, task):
                    links[edge[0]] = edge[1]
                    if k == "R03":
                        link03[edge[0]] = edge[1]
        before = c.record["decisions"]
        if link03:
            count["cases_with_R03_link"] += 1
            trial = policy.assess(rows, links=link03, queue=False)["decisions"]
            effects.update(k for k in before if trial[k] != before[k])
        both = policy.assess(rows, certified=scopes, links=links, queue=False)[
            "decisions"
        ]
        assert all(
            both[k] == before[k] or (before[k], both[k]) == (policy.UNK, policy.YES)
            for k in before
        )
        changed = {k for k in before if before[k] != both[k]}
        missing = policy.UNK in both.values()
        count.update(
            cases=1,
            unknown_before=sum(d == policy.UNK for d in before.values()),
            changed_to_yes=len(changed),
            reference_yes=sum(ref[k] == policy.YES for k in changed),
            reference_no=sum(ref[k] == policy.NO for k in changed),
            unscored=sum(ref[k] not in {policy.YES, policy.NO} for k in changed),
            unresolved_reference_no=sum(
                ref[k] == policy.NO and both[k] == policy.UNK for k in ref
            ),
            cases_without_unknown=int(not missing),
            cases_requiring_financial_check=int(needs_register),
            cases_without_either=int(not missing and not needs_register),
        )

    # Under unit costs, whole applications have disjoint tasks by construction.
    costs = sorted(pending_hist.elements())
    limits = {
        b: sum(sum(costs[:j]) <= b for j in range(1, len(costs) + 1))
        for b in schedule.BUDGETS
    }
    routing["observed_patterns"] = len(observed)
    return {
        "static_routing": routing,
        "simulated_confirmations": count,
        "changed_rules_if_R03_link_confirmed": effects,
        "all_lookups_per_case_histogram": pending_hist,
        "max_cases_with_all_lookups_scheduled": limits,
    }


def main():
    logs, data = baseline.inputs()
    refs = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    output = {
        "schedule": schedule.study(logs),
        "diagnostics": sensitivity(logs, refs),
        "synthetic_views": {k: compare_views(k) for k in ("score", "lifecycle")},
    }
    payload = json.dumps(output, sort_keys=True, indent=2)
    Path(__file__).with_name("diagnostics.json").write_text(
        payload + "\n", encoding="utf-8"
    )
    print(payload)


if __name__ == "__main__":
    main()
