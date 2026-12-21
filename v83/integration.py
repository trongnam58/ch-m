"""One private projection for single cases and cohorts. Never infer a legal verdict."""

import csv
import json
from collections import Counter, defaultdict
from io import StringIO

from v5.graph import key
from v52.controls import kg, visible
from v55.engine import load_ledger
from v80.core import Case
from v82 import sql_audit
from v82.workflow import (
    CONFLICT,
    FIELDS,
    NO,
    OFF,
    UNK,
    YES,
    budgets,
    channels,
    schedule,
)

from . import finance, matched

BINARY = {YES, NO}
SOURCE_REGISTERS = {
    "R14": "offer_register",
    "R20": "application_register",
    "R21": "cost_register",
}


def review_reasons(decision, observation, agrees, source, screen):
    """Separate a disagreement from the common situation of a non-decisive baseline."""
    reasons = []
    if decision in {UNK, CONFLICT}:
        reasons.append("pending")
    if screen and decision == UNK:
        reasons.append("screened")
    if not agrees:
        reasons.append("engine_disagreement")
    if CONFLICT in {decision, observation}:
        reasons.append("conflict")
    if (decision == OFF) != (observation == OFF):
        reasons.append("activation_mismatch")
    elif {decision, observation} == BINARY:
        reasons.append("opposite_results")
    elif decision in BINARY and observation == UNK:
        reasons.append("uncertain_observation")
    elif decision == UNK and observation in BINARY:
        reasons.append(
            "verify_counterexample" if observation == NO else "verify_support"
        )
    if source not in {"corroborated", "not_requested"}:
        reasons.append("source_" + source)
    return reasons


def _source_task(case, code, status):
    field = FIELDS[code]
    targets = []
    for path in case.record["details"][code]["citations"]:
        if not path or path[-1] not in case.index:
            continue
        event = case.index[path[-1]]
        values = event.values
        targets.append(
            {
                "event": event.eid,
                "as_of_ns": event.time,
                "version": values.get("version"),
                "source": values.get("source"),
                "currency": next(
                    (
                        values.get(k)
                        for k in ("currency", "Currency", "case:Currency")
                        if values.get(k)
                    ),
                    None,
                ),
            }
        )
    available = bool(targets) and all(all(t[k] is not None for k in t) for t in targets)
    return {
        "action": "verify_independent_source",
        "source": SOURCE_REGISTERS[code],
        "target": field,
        "targets": targets,
        "cost": None,
        "status": "resolve_source_conflict"
        if status == "conflict"
        else "external_required"
        if available
        else "blocked_missing_provenance",
    }


def evaluate_case(rows, *, assertions=(), allowed_sources=None):
    """Operator-only data. Identities, evidence and version pointers remain private."""
    if not rows:
        raise ValueError("An identified application is required")
    case = Case(rows)
    trace = {k: item["status"] for k, item in kg(visible(rows), False)["rules"].items()}
    findings = case.findings(probe=False)
    signals = channels(case.record, trace)
    checks = matched.compare(rows)
    secondary = sql_audit.evaluate(rows)
    if (
        checks["kg"].keys() != checks["sql"].keys()
        or set(secondary) & set(checks["kg"])
        or set(signals) != set(secondary) | set(checks["kg"])
    ):
        raise ValueError("Incomplete rule partition")
    facts = tuple(assertions)
    for code, item in signals.items():
        decision = item["decision"]
        finding = findings[code]
        if code in FIELDS and decision != OFF:
            item["source_check"] = finance.check(
                case, code, assertions=facts, allowed_sources=allowed_sources
            )
        source = item["source_check"]
        paired = code in checks["kg"]
        observation = checks["kg"][code] if paired else secondary[code]
        sql = checks["sql"][code] if paired else secondary[code]
        agrees = observation == sql if paired else decision == sql["state"]
        reasons = review_reasons(
            decision, observation["state"], agrees, source, item["screen"]
        )
        proof = [
            {"uid": uid, "event": case.index[uid].eid, "activity": case.index[uid].act}
            for uid in finding["proof"]
        ]
        requests = list(finding["requests"])
        if source not in {"corroborated", "not_requested"}:
            requests.append(_source_task(case, code, source))
        if not agrees or any(
            reason in reasons
            for reason in (
                "opposite_results",
                "activation_mismatch",
                "uncertain_observation",
                "conflict",
            )
        ):
            requests.append(
                {
                    "action": "review_scope_and_link",
                    "source": "event_log",
                    "target": code,
                }
            )
        if reasons and not requests:
            requests.append(
                {"action": "inspect_evidence", "source": "event_log", "target": code}
            )
        item.update(
            observation=observation,
            observation_scope="kg_sql" if paired else "sql_audit",
            sql_agrees=agrees,
            proof_status=finding["proof_status"],
            proof=proof,
            technical_certificate=decision
            if decision in BINARY and proof and not reasons
            else None,
            requests=requests,
            trace_status=trace[code],
            review_reasons=reasons,
            reconcile=bool(reasons),
        )
        if not agrees and paired:
            item["sql_observation"] = sql
    return {
        "rules": signals,
        "decisions": case.record["decisions"],
        "revision": case.graph.revision,
        "event_count": len(rows),
        "legal_verdict": None,
        "scope": "technical_only",
    }


def _json_lines(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def review_csv(cases, ordered):
    """One row per pair, up to three work streams. Only priced lookups get a cost."""
    priced = {(r["case_key"], r["rule"]): r for r in ordered}
    if len(priced) != len(ordered):
        raise ValueError("Duplicate priced pair")
    rows = []
    for cid, case in cases.items():
        for code, item in case["rules"].items():
            base = priced.pop((cid, code), None)
            if (base is not None) != (item["decision"] in {UNK, CONFLICT}):
                raise ValueError("Detached priced work")
            if not item["review_reasons"]:
                continue
            tasks = item["requests"]
            if not tasks:
                raise ValueError("Missing review action")
            source_status = next(
                (
                    t["status"]
                    for t in tasks
                    if t["action"] == "verify_independent_source"
                ),
                "",
            )
            rows.append(
                (
                    base["rank"] if base else "",
                    cid,
                    code,
                    item["decision"],
                    item["screen"],
                    "|".join(item["review_reasons"]),
                    "|".join(sorted({t["source"] for t in tasks})),
                    "|".join(sorted({t["action"] for t in tasks})),
                    source_status,
                    base["new_cost"] if base else "",
                )
            )
    if priced:
        raise ValueError("Unexpected priced pairs")
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        (
            "lookup_rank",
            "case_key",
            "rule",
            "state",
            "screen",
            "reasons",
            "sources",
            "actions",
            "source_status",
            "lookup_cost",
        )
    )
    writer.writerows(sorted(rows, key=lambda r: (r[0] == "", r[0], r[1], r[2])))
    return stream.getvalue()


def _priced(queue, signals, labels):
    # The frozen simulator treats empty task groups as free successes. Reject them.
    if any(
        not r["tasks"]
        or any(
            not t["lookup"] or type(t["cost"]) is not int or t["cost"] <= 0
            for t in r["tasks"]
        )
        for r in queue
    ):
        raise ValueError("Unpriced or empty task group")
    ordered = schedule(queue, signals)
    stats = {
        "original": budgets(queue, labels),
        "priority": budgets(ordered, labels),
        "reserve10": budgets(ordered, labels, 10),
    }
    if len({tuple(x["cap"] for x in values) for values in stats.values()}) != 1:
        raise ValueError("Different budget caps")
    return ordered, stats


def summarize(cases, baseline, ledger):
    """Recompute totals and queues from the private records and pinned reference."""
    base = {
        r["case_key"]: r["decisions"] for r in _json_lines(baseline / "decisions.jsonl")
    }
    if not cases or cases.keys() != base.keys():
        raise ValueError("Unexpected cohort")
    by_rule = defaultdict(Counter)
    totals = Counter()
    alerts = Counter()
    for cid, case in cases.items():
        if (
            case["decisions"] != base[cid]
            or case["rules"].keys() != base[cid].keys()
            or len(base[cid]) != 22
            or not case["revision"]
            or case["legal_verdict"] is not None
            or case["event_count"] <= 0
        ):
            raise ValueError("Case or decision drift")
        for code, item in case["rules"].items():
            state, obs = item["decision"], item["observation"]["state"]
            source = item["source_check"]
            reasons = review_reasons(
                state, obs, item["sql_agrees"], source, item["screen"]
            )
            proof = item["proof"]
            expected = state if proof and state in BINARY and not reasons else None
            if (
                state != base[cid][code]
                or item["review_reasons"] != reasons
                or bool(reasons) != item["reconcile"]
                or item["technical_certificate"] != expected
                or item["legal_verdict"] is not None
                or bool(proof) != item["proof_status"].startswith("stable_")
                or any(not t["event"] or not t["uid"] for t in proof)
            ):
                raise ValueError("Invalid review or proof")
            required = code in FIELDS and state != OFF
            requests = [
                t
                for t in item["requests"]
                if t["action"] == "verify_independent_source"
            ]
            if required != (source == "unverified") or len(requests) != int(required):
                raise ValueError("Unexpected financial verification in log-only run")
            if requests:
                alerts[requests[0]["source"] + "/" + requests[0]["status"]] += 1
            priced = state in (UNK, CONFLICT)
            fields = Counter(
                pairs=1,
                decisive=int(state in BINARY),
                violation=int(state == NO),
                screened=int(item["screen"]),
                stable=int(bool(proof)),
                certified=int(expected is not None),
                review=int(bool(reasons)),
                priced=int(priced),
                financial=int(required),
                overlap=int(priced and required),
                disagreement=int(not item["sql_agrees"]),
                opposite=int({state, obs} == BINARY),
                paired=int(item["observation_scope"] == "kg_sql"),
            )
            fields["observed_" + obs] += 1
            by_rule[code].update(fields)
            totals.update(fields)
    queue = list(_json_lines(baseline / "queue.jsonl"))
    _, _, labels = load_ledger(ledger)
    if labels.keys() != cases.keys():
        raise ValueError("Unpaired reference")
    ordered, stats = _priced(
        queue, {cid: case["rules"] for cid, case in cases.items()}, labels
    )
    summary = {
        "cases": len(cases),
        "events": sum(c["event_count"] for c in cases.values()),
        "stats": dict(totals),
        "rules": {k: dict(v) for k, v in by_rule.items()},
        "budgets": stats,
        "source_alerts": dict(alerts),
        "legal_verdict": None,
    }
    return summary, review_csv(cases, ordered)


def evaluate_logs(logs, baseline, ledger, output):
    cases = {key(cid): evaluate_case(rows) for cid, rows in sorted(logs.items())}
    summary, csv_text = summarize(cases, baseline, ledger)
    with (output / "operator.jsonl").open("x", encoding="utf8", newline="\n") as stream:
        for cid, item in cases.items():
            stream.write(
                json.dumps(
                    {"case_key": cid, **item},
                    ensure_ascii=False,
                    sort_keys=True,
                    allow_nan=False,
                )
                + "\n"
            )
    (output / "queue.csv").write_text(csv_text, encoding="utf-8-sig", newline="")
    return summary
