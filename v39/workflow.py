"""Unified 22-rule review. Separate application, object, and support semantics."""

from collections import Counter, defaultdict
from functools import lru_cache

import pandas as pd

from src.kg import loan_workflow as wf
from src.loan_v3 import common as c
from v37 import policy, screen
from v38 import engine
from v38 import model as m

from . import CODES, PLAN, evidence


@lru_cache(maxsize=1)
def catalog():
    contracts = policy.catalog()
    if set(contracts) != set(CODES) or list(wf.CHANNELS) != PLAN["channels"]:
        raise ValueError("Unexpected control set or channels")
    return contracts


def read(path, sha, ids=None):
    frame = pd.read_parquet(c.check_sha(path, sha)).reset_index(drop=True)
    if wf.CASE not in frame or "_position" in frame:
        raise ValueError("Invalid log schema")
    frame["_position"] = range(len(frame))
    if ids is not None:
        frame = frame.loc[frame[wf.CASE].isin(ids)]
    if frame.empty or frame[wf.CASE].isna().any():
        raise ValueError("Empty log or unknown case")
    logs = {}
    for key, part in frame.groupby(wf.CASE, sort=False, observed=True):
        cid = str(key).strip()
        if not cid or cid in logs:
            raise ValueError("Ambiguous case")
        for field in ("source", "version"):
            if field in part and (
                part[field].nunique(dropna=False) != 1
                or not str(part[field].iloc[0]).strip()
                or pd.isna(part[field].iloc[0])
            ):
                raise ValueError("Unknown or mixed namespace")
        logs[cid] = part.to_dict("records")
    if ids is not None and set(ids) != set(logs):
        raise ValueError("ID selection changed")
    c.check_sha(path, sha)
    return logs


def observations(rows):
    return tuple(m.parse(row["_position"], row) for row in rows)


def legacy(case, source, channel):
    results = {}
    for k, rule in catalog().items():
        row = screen.evaluate(
            case, rule, channel, source, stage="completed" if k == "R12" else None
        )
        items = []
        for d in row["evidence"]:
            i = d["anchor"]["source_row"] if d["anchor"] else None
            proof = [x["source_row"] for x in d["witnesses"] if x["source_row"] != i]
            needs = d["requests"][0]["tasks"] if d["requests"] else []
            if k == "R12" and any(t.startswith("contact") for t in needs):
                needs = [t for t in needs if not t.startswith("contact")] + [
                    "contact_content" if d["observed"] == "SATISFIED" else "contact"
                ]
            state = d["observed"]
            items.append(
                {
                    "anchor": i,
                    "status": state
                    if state in ("SATISFIED", "VIOLATION", "CONFLICT")
                    else "UNKNOWN",
                    "witness": proof[0] if proof else None,
                    "related": proof,
                    "reason": state,
                    "requests": needs,
                }
            )
        results[k] = engine.result(items)
    return results


def auxiliary(events, raw, applied, bridge, bad_owners=(), conflicts=()):
    """Additional, explicit probes. Do not relabel the original application rules."""
    out = {k: [] for k in PLAN["auxiliary"]}
    ordered = sorted(events, key=m.chronological)
    graph = engine.Graph(ordered)
    origins = [e for e in graph.events if e.act == m.CREATE]

    def add(k, anchor, owner, state, reason, path):
        out[k].append(
            {
                "anchor": anchor,
                "owner": owner,
                "status": state,
                "reason": reason,
                "path": path,
            }
        )

    def resolved(d):
        return len(d["path"]) == 3 and d["reason"] in (
            "same_accepted_offer",
            "failed_OfferedAmount",
            "missing_OfferedAmount",
        )

    for item in bridge["R14"]["anchors"]:
        path = item["path"]
        if not resolved(item):
            add(
                "R06", item["anchor"], None, "UNKNOWN", "no_unique_accepted_offer", path
            )
            continue
        owner = raw[path[-1]].get("EventID")
        bypos = {e.pos: e for e in ordered}
        pending = bypos[item["anchor"]]
        prefix = engine.Graph(
            [x for x in ordered if x.time is None or x.time <= pending.time]
        )
        refused = [
            e
            for e in ordered
            if e.act == "O_Refused"
            and e.owner == owner
            and not prefix.edge(e)
            and e.time < pending.time
        ]
        add(
            "R06",
            item["anchor"],
            owner,
            "CONFLICT" if refused else "UNKNOWN",
            "same_offer_refused_before_pending"
            if refused
            else "no_observed_refusal_on_this_offer",
            path + [e.pos for e in refused],
        )
    for d in applied["R03"]["anchors"]:
        link = next(
            (
                b
                for b in bridge["R14"]["anchors"]
                if b["anchor"] == d["witness"]
                and resolved(b)
                and b["path"][1] == d["anchor"]
            ),
            None,
        )
        add(
            "R03",
            d["anchor"],
            link.get("owner") if link else None,
            "SATISFIED" if link and d["status"] == "SATISFIED" else "UNKNOWN",
            "adjacency_and_link" if link else "unresolved_chain",
            list(reversed(link["path"])) if link else [d["anchor"]],
        )
    for origin in origins:
        cost = m.number(raw[origin.pos].get("MonthlyCost"))
        state = (
            "UNKNOWN"
            if cost is None or graph.edge(origin)
            else "SATISFIED"
            if cost > 0
            else "VIOLATION"
        )
        if origin.owner in bad_owners:
            state = "CONFLICT"
        add(
            "R21",
            origin.pos,
            origin.owner,
            state,
            "monthly_cost_per_offer",
            [origin.pos],
        )
    for a in graph.events:
        if a.act != "A_Cancelled":
            continue
        for origin in origins:
            if (
                a.time is None
                or a.life != "complete"
                or graph.edge(origin)
                or a.eid in graph.conflicts
                or not a.eid
                or origin.time == a.time
                or a.pos in conflicts
                or origin.owner in bad_owners
            ):
                for code in ("R11", "R22"):
                    add(
                        code,
                        a.pos,
                        origin.owner,
                        "UNKNOWN",
                        "unresolved_lifecycle_or_time",
                        [a.pos, origin.pos],
                    )
                continue
            if origin.time > a.time:
                continue
            ends = [
                e
                for e in graph.by_owner[origin.owner]
                if e.act in ("O_Refused", m.CANCEL, m.ACCEPT) and not graph.edge(e)
            ]
            if any(e.time < a.time for e in ends):
                continue
            for code, limit in (("R11", None), ("R22", 30 * m.DAY)):
                hit = next(
                    (
                        e
                        for e in sorted(ends, key=m.chronological)
                        if e.act == m.CANCEL
                        and e.time > a.time
                        and (limit is None or e.time - a.time <= limit)
                    ),
                    None,
                )
                add(
                    code,
                    a.pos,
                    origin.owner,
                    "SATISFIED" if hit else "UNKNOWN",
                    "cancel_after_application" if hit else "verify_open_offer",
                    [origin.pos, a.pos] + ([hit.pos] if hit else []),
                )
    return out


def inspect(rows, source, channel, ranking=None):
    from . import bridge

    index = {e["_position"]: e for e in rows}
    if len(index) != len(rows):
        raise ValueError("Overlapping rows")
    case = screen.graph(rows)
    events = observations(rows)
    bypos = {e.pos: e for e in events}
    legacy_panel = legacy(case, source, channel)
    direct = engine.object_panel(events, channel)
    pending = bridge.evaluate(rows)
    flags = evidence.anomalies(events)
    prefixes = evidence.pending_alerts(events)
    verification = evidence.corroboration(events)
    conflicts = {case.nodes[i][1]["_position"] for i in case.conflicts}
    bad_owners = {bypos[i].owner for i in conflicts if bypos[i].owner}
    result = {}
    for code, original in legacy_panel.items():
        rule = catalog()[code]
        origin = (
            "offer"
            if code in direct
            else "accepted_offer"
            if code in pending
            else "application"
        )
        row = direct.get(code, pending.get(code, original))
        report = dict(
            row, scope=origin, clause=rule.clause, original_status=original["status"]
        )
        if origin != "application":
            report["original_evidence"] = original["anchors"]
        neg = rule.template.startswith("Not ")
        for d in row["anchors"]:
            event = bypos.get(d["anchor"])
            if origin == "offer" and event:
                d["owner"] = event.owner
                if event.owner in flags:
                    d["structural_warning"] = flags[event.owner]
                if event.owner in bad_owners or event.pos in conflicts:
                    d["status"] = "CONFLICT"
                    d["reason"] = "conflicting_source_id"
                    d["requests"] = ["resolve_identity"]
            if origin == "accepted_offer" and d.get("owner") in prefixes.get(
                d["anchor"], {}
            ):
                d["structural_warning"] = prefixes[d["anchor"]][d["owner"]]
            check = evidence.return_check(d, verification)
            if check:
                d["corroboration"] = check
                # Same-log corroboration cannot rule out jointly corrupted IDs.
                d["requires_external_reconciliation"] = True
                d["requests"] = [*d["requests"], "independent_link_register"]
                if not check["consistent"]:
                    d["structural_warning"] = d.get("structural_warning", []) + [
                        "verify_return_path"
                    ]
            d["supported"] = evidence.gate(code, d, d.get("structural_warning"), neg)
            d["absence_dependent"] = evidence.gate(
                code, d, False, neg
            ) == "UNKNOWN" and d["status"] in ("SATISFIED", "VIOLATION")
            if ranking and event and event.pos in ranking:
                d["unverified_candidates"] = ranking[event.pos][:2]
        report["status"] = evidence.summarize(x["status"] for x in row["anchors"])
        report["supported"] = evidence.summarize(x["supported"] for x in row["anchors"])
        result[code] = report
    probes = auxiliary(events, index, legacy_panel, pending, bad_owners, conflicts)
    return {
        "channel": channel,
        "rules": result,
        "identity_warnings": flags,
        "additional_evidence": probes,
        "legal_verdict": None,
        "review": evidence.plan(result),
    }


def run(logs, source, rank_models=None):
    reports = []
    queue = []
    counts = defaultdict(Counter)
    for cid, rows in logs.items():
        events = observations(rows)
        from .learning import rank

        ranking = (
            rank(events, None, method="chronology")
            if rank_models is None
            else rank(events, rank_models[cid])
        )
        for ch in PLAN["channels"]:
            result = inspect(rows, source, ch, ranking)
            result.update(case=cid, input=source)
            plan = result.pop("review")
            reports.append(result)
            if plan["demands"]:
                queue.append(dict(plan, case=cid, channel=ch, input=source))
            cnt = counts[ch]
            for v in result["rules"].values():
                cnt["pairs"] += 1
                cnt["trace_" + v["status"]] += 1
                cnt["supported_" + v["supported"]] += 1
                cnt["count_" + v["scope"]] += 1
            cnt["review_demands"] += len(plan["demands"])
            cnt["independent_cost"] += plan["independent_cost"]
            cnt["joint_cost"] += plan["joint_cost"]
    return {
        "records.jsonl": reports,
        "review.jsonl": queue,
        "summary.json": {
            "cases": len(logs),
            "events": sum(map(len, logs.values())),
            "channels": dict(counts),
            "legal_status": "REVIEW",
            "ranking": "neural" if rank_models is not None else "chronology",
        },
    }
