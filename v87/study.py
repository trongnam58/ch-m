"""Dev sensitivity analysis, isolated from the real evidence adapter."""

from collections import Counter

from v5.graph import key
from v55 import policy
from v83 import release
from v85 import controls, review

from . import control, evidence, finance, workflow
from .integrity import BINARY

SCOPE = set(evidence.SCOPE.values())
LINK = {"link_register"}
CALL = {"no_completed_call_since_opening"}
SEND = {"complete_dispatch_inventory"}
PROFILES = {
    "raw": set(),
    "links": LINK,
    "calls": CALL,
    "dispatch": SEND,
    "scope": SCOPE,
    "scope_links": SCOPE | LINK,
    "scope_links_calls": SCOPE | LINK | CALL,
    "combined": SCOPE | LINK | CALL | SEND,
}


def simulate(rows, raw):
    """No stored receipts. Model the upper scenario where every queried fact is true."""
    options = raw["checked"]["requests"]
    decisions = {"raw": raw["decisions"]}
    for name, kinds in PROFILES.items():
        if not kinds:
            continue
        docs = tuple(
            evidence.Receipt(q, "what-if", str(i), 0, 2)
            for i, q in enumerate(options)
            if q.kind in kinds
        )
        if name == "combined":
            combined = workflow.inspect(
                rows, now=1, receipts=docs, trusted=docs.__contains__
            )
            decisions[name] = combined["decisions"]
        else:
            decisions[name] = evidence.decide(
                rows, raw["case"], docs, now=1, trusted=docs.__contains__
            )["decisions"]
        if any(
            decisions[name][k] != v
            for k, v in decisions["raw"].items()
            if v != policy.UNK
        ):
            raise ValueError("Unexpected change outside unknown pairs")
    return decisions, combined


def inventory(batch):
    counter = Counter()
    for r in batch.values():
        manual = set(r["exceptions"])
        waiting = set(r["source_queue"])
        counter.update(
            cases=1,
            events=len(r["case"].graph.events),
            manual_cases=int(bool(manual)),
            manual_pairs=len(manual),
            manual_lookups=len(r["work"]["sources"]),
            source_cases=int(bool(waiting)),
            source_pairs=len(waiting),
            overlapping_pairs=len(manual & waiting),
            pending_pairs=len(manual | waiting),
            no_remaining_work=int(not (manual or waiting)),
            verified_export=len(r["verified_export"]),
            binary_without_pending=sum(
                v in BINARY and k not in manual | waiting
                for k, v in r["decisions"].items()
            ),
        )
    return dict(counter)


def scenarios(batch):
    prices = dict.fromkeys(finance.FIELDS, 1)
    return finance.plans(batch.values(), prices=prices, budget=3)


def score(predictions, truth):
    totals = {k: Counter() for k in PROFILES}
    unresolved = Counter()
    if truth.keys() != predictions.keys():
        raise ValueError("Different cohorts")
    for uid, predicted in predictions.items():
        target = {k: v for k, v in truth[uid].items() if v in BINARY}
        for name, decisions in predicted.items():
            decided = {k: decisions[k] for k in target if decisions[k] in BINARY}
            totals[name].update(
                scorable=len(target),
                binary=len(decided),
                errors=sum(v != target[k] for k, v in decided.items()),
                counterexamples=sum(v == policy.NO for v in decided.values()),
                complete_scored_cases=int(len(decided) == len(target)),
                no_unknown_cases=int(policy.UNK not in decisions.values()),
            )
            if name == "combined":
                unresolved.update(target.keys() - decided.keys())
    if totals["raw"]["binary"] != 1029 or totals["raw"]["scorable"] != 1708:
        raise ValueError("Different development baseline")
    return {k: dict(v) for k, v in totals.items()}, dict(unresolved)


def measure(logs, data):
    raw = workflow.audit_batch(logs, now=1)
    ops = {
        v["case_key"]: v
        for v in release.integration._json_lines(release.OUT / "dev/operator.jsonl")
    }
    if set(ops) != set(map(key, logs)):
        raise ValueError("Changed operator cohort")
    predicted = {}
    combined = {}
    queries = Counter()
    for cid, r in raw.items():
        op = ops[key(cid)]
        review.validate_case(logs[cid], op)
        if r["decisions"] != op["decisions"] or set(r["source_queue"]) | set(
            r["exceptions"]
        ) != {k for k, item in op["rules"].items() if item["review_reasons"]}:
            raise ValueError("Changed baseline review obligations")
        queries.update(q.kind for q in r["checked"]["requests"])
        predicted[key(cid)], combined[cid] = simulate(logs[cid], r)
    checks = control.controls(logs, raw)
    truth = controls.references(
        release._paths("dev")[1], data["stress"]["audit"]["ledger"]
    )
    profiles, residual = score(predicted, truth)
    return {
        "observed": inventory(raw),
        "requests": dict(queries),
        "controls": checks,
        "hypothetical_work": inventory(combined),
        "profiles": profiles,
        "residual": residual,
        "subscriptions_before": scenarios(raw),
        "subscriptions_after": scenarios(combined),
    }
