"""Technical claims for observed activations and stronger application-level conclusions."""

import json
from collections import Counter, defaultdict

from src.loan_v3 import common as c
from v38 import comparators
from v38 import model as m
from v39 import evidence as ev
from v39 import learning as chronological
from v39 import workflow as prior
from v40 import provenance as pv
from v40 import workflow as base

from . import CODES, CONFIRM, PLAN, TRAPS, VERSION


def catalog(upstream=None):
    base.check_catalog(upstream)
    if list(prior.catalog()) != list(CODES):
        raise ValueError("Wrong primary inventory")
    if upstream is not None:
        records = {
            x["rule_id"]: x
            for x in json.loads(
                comparators.read_upstream(upstream)["benchmark_rules_30.json"]
            )
        }
        for k, (scope, kind) in PLAN["traps"].items():
            r = records[k]
            if (r["is_trap"], r["tier"], r["trap_scope"], r["trap_type"]) != (
                True,
                "Tier3_BaselessTrap",
                scope,
                kind,
            ):
                raise ValueError("Invalid trap metadata")


def integrity_of(cid, rows, manifest):
    state = pv.match(cid, rows, manifest)
    if state == "attested" and c.key(manifest) not in PLAN["approved_receipts"]:
        return "matched"
    return state


def strict(k, observed, state):
    if state in ("mismatch", "unlisted"):
        return "UNKNOWN"
    if (
        observed == "SATISFIED"
        and k not in PLAN["positive_existence"]
        and state != "attested"
    ):
        return "UNKNOWN"
    return observed


def combine(rows, source, channel, integrity="unavailable", ranking=None, refs=None):
    if integrity == "attested" and not PLAN["approved_receipts"]:
        raise ValueError("No independent issuer pinned")
    record = base.combine(rows, source, channel, integrity, ranking, refs)
    panel = record["rules"]
    probes = {}
    for k in TRAPS:
        row = panel.pop(k)
        diagnostic = row["status"]
        if k == "R30" and not any(x[m.wf.ACT] == m.CREATE for x in rows):
            diagnostic = "INACTIVE"
        decision = (
            "UNKNOWN" if k == "R25" or diagnostic != "SATISFIED" else row["supported"]
        )
        if integrity in ("mismatch", "unlisted"):
            decision = "UNKNOWN"
        probes[k] = {
            "scope": PLAN["traps"][k][0],
            "type": PLAN["traps"][k][1],
            "clause": None,
            "technical_only": diagnostic,
            "decision": decision,
        }
    record["probes"] = probes
    coverage = set()
    for k, row in panel.items():
        if k in CONFIRM and row["status"] == "VIOLATION":
            raise ValueError("Confirmation contract changed")
        row["capability"] = "confirm_or_review" if k in CONFIRM else "two_sided"
        observed = (
            "UNKNOWN" if integrity in ("mismatch", "unlisted") else row["supported"]
        )
        row["observed"] = observed
        row["supported"] = strict(k, observed, integrity)
        row["needs_activation_coverage"] = (
            observed == "SATISFIED" and row["supported"] == "UNKNOWN"
        )
        if row["needs_activation_coverage"] or any(
            d["absence_dependent"] for d in row["anchors"]
        ):
            coverage.add(k)
        for d in row["anchors"]:
            d["support_scope"] = "recorded_activation"
            if row["needs_activation_coverage"]:
                d["requests"] = sorted(set(d["requests"]) | {"verify_record_coverage"})
            if refs is not None:
                pv.cite(k, d, refs)
                d["proof_sha256"] = c.key(
                    VERSION, k, d["proof_sha256"], row["observed"], row["supported"]
                )
    record["coverage_requests"] = sorted(coverage)
    record["review"] = ev.plan(panel)
    return record


def run(logs, source, manifest=None, models=None):
    requests = offered = 0
    reports = []
    queue = []
    events_out = []
    stats = defaultdict(Counter)
    integrity = Counter()
    for cid, rows in logs.items():
        refs = pv.index(cid, rows, source)
        events = prior.observations(rows)
        if models is None:
            ranking = chronological.rank(events, None, method="chronology")
        else:
            from .learning import rank

            ranking = rank(events, models[cid])
        state = integrity_of(cid, rows, manifest)
        integrity[state] += 1
        requests += len(ranking)
        offered += sum(bool(x) for x in ranking.values())
        events_out.append(
            {
                "case": cid,
                "source": source,
                "integrity": state,
                "rows": list(refs.values()),
            }
        )
        for channel in PLAN["channels"]:
            record = combine(rows, source, channel, state, ranking, refs)
            record.update(case=cid, input=source)
            review = record.pop("review")
            reports.append(record)
            if review["demands"] or state in ("mismatch", "unlisted"):
                queue.append(
                    dict(
                        review, case=cid, channel=channel, input=source, integrity=state
                    )
                )
            counter = stats[channel]
            for outcome in record["rules"].values():
                counter["pairs"] += 1
                counter["observed_" + outcome["observed"]] += 1
                counter["trace_" + outcome["status"]] += 1
                counter["supported_" + outcome["supported"]] += 1
            counter.update(
                independent_cost=review["independent_cost"],
                joint_cost=review["joint_cost"],
                review_demands=len(review["demands"]),
            )
    missing = (
        sorted(set(manifest["cases"]) - {c.key(cid) for cid in logs})
        if manifest
        else []
    )
    return {
        "records.jsonl": reports,
        "review.jsonl": queue,
        "evidence.jsonl": events_out,
        "summary.json": {
            "cases": len(logs),
            "events": sum(map(len, logs.values())),
            "channels": dict(stats),
            "rules": len(CODES),
            "integrity": dict(integrity),
            "missing_case_hashes": missing,
            "legal_status": "REVIEW",
            "ranking": "chronology" if models is None else PLAN["rank"],
            "ranking_queries": requests,
            "ranking_suggestions": offered,
        },
    }
