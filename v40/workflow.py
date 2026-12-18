"""Twenty-five technical controls with separate observed and supported judgments."""

import json
from collections import Counter, defaultdict

from src.loan_v3 import common as c
from v38 import comparators
from v39 import evidence as ev
from v39 import learning as chronological
from v39 import workflow as prior

from . import CODES, PLAN
from . import provenance as pv


def check_catalog(upstream=None):
    from . import rules

    if set(CODES) != set(prior.catalog()) | set(PLAN["extra"]) or tuple(
        rules.CODES
    ) != tuple(PLAN["extended"]):
        raise ValueError("Rule inventory changed")
    if upstream is not None:
        files = comparators.read_upstream(upstream)
        records = {
            r["rule_id"]: r for r in json.loads(files["benchmark_rules_30.json"])
        }
        for code, spec in PLAN["extra"].items():
            r = records[code]
            guard = [r["attr"], r["op"], r["val"]] if r["attr"] else None
            actual = [
                r["article_id"].replace("Article ", "Art"),
                r["template"],
                r["act_a"],
                r["act_b"],
                guard,
                r["time_max"],
            ]
            if actual != spec:
                raise ValueError("Reference predicate drift")
    return True


def supported(code, d, matched=False):
    status = d["status"]
    if d.get("structural_warning") or status not in ("SATISFIED", "VIOLATION"):
        return (
            "UNKNOWN"
            if d.get("structural_warning") and status != "CONFLICT"
            else status
        )
    if d.get("requires_external_reconciliation"):
        return "UNKNOWN"
    if code == "R21" and d.get("reason") == "nonpositive_monthly_cost":
        return "VIOLATION"
    if matched:
        return status
    return ev.gate(code, d, False, code in {"R02", "R06", "R10"})


def apply_support(code, d, integrity):
    valid = integrity == "attested"
    base = supported(code, d)
    d["supported"] = supported(code, d, valid)
    d["absence_dependent"] = (
        base == "UNKNOWN"
        and d["status"] in ("SATISFIED", "VIOLATION")
        and not d.get("structural_warning")
        and not d.get("requires_external_reconciliation")
    )
    if valid:
        d["absence_dependent"] = False
        d["requests"] = [s for s in d["requests"] if s != "verify_record_coverage"]
    elif integrity in ("mismatch", "unlisted"):
        if d["supported"] in ("SATISFIED", "VIOLATION"):
            d["supported"] = "UNKNOWN"
        d["requests"] = sorted(set(d["requests"]) | {"verify_record_coverage"})
    if code in ("R25", "R29") and d["status"] != "INACTIVE":
        d["requests"] = sorted(
            set(d["requests"])
            | {"contact_content" if d["status"] == "SATISFIED" else "contact"}
        )


def combine(rows, source, channel, integrity="unavailable", ranking=None, refs=None):
    from .rules import evaluate

    base = prior.inspect(rows, source, channel, ranking)
    old = base["rules"]
    upgrades = evaluate(rows, channel)
    if set(upgrades) != set(PLAN["extended"]):
        raise ValueError("Incomplete enhanced controls")
    for code, update in upgrades.items():
        original = old.get(code, {})
        update.update(
            original_status=original.get("original_status"),
            original_evidence=original.get(
                "original_evidence", original.get("anchors", [])
            ),
            clause=original.get("clause") or PLAN["extra"][code][0],
            scope="application"
            if code in ("R08", "R25", "R30")
            else "accepted_offer"
            if code in ("R03", "R06")
            else "offer",
        )
        if code == "R29":
            update["target_scope"] = "application"
        old[code] = update
    absent = []
    for k in CODES:
        result = old[k]
        for d in result["anchors"]:
            if ranking is not None and d["anchor"] in ranking:
                d["unverified_candidates"] = ranking[d["anchor"]][:2]
            if k in ("R03", "R06") and d.get("owner"):
                p = next(
                    (
                        x
                        for x in old["R14"]["anchors"]
                        if x.get("owner") == d["owner"] and x["anchor"] in d["path"]
                    ),
                    None,
                )
                if p and p.get("requires_external_reconciliation"):
                    d["requests"] = list(d["requests"]) + ["independent_link_register"]
                    d["requires_external_reconciliation"] = True
                if p and p.get("structural_warning"):
                    d["structural_warning"] = p["structural_warning"]
            apply_support(k, d, integrity)
            if d["absence_dependent"]:
                absent.append(k)
            if refs is not None:
                pv.cite(k, d, refs)
        result["supported"] = ev.summarize(x["supported"] for x in result["anchors"])
        result["n"] = len(result["anchors"])
        result["status"] = ev.summarize(x["status"] for x in result["anchors"])
    base["review"] = ev.plan(old)
    base["additional_evidence"] = {}
    base["export_integrity"] = integrity
    base["coverage_requests"] = sorted(set(absent))
    return base


def run(logs, source, manifest=None, models=None):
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
        state = pv.match(cid, rows, manifest)
        integrity[state] += 1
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
            "ranking": "chronology" if models is None else "calibrated_gnn",
        },
    }
