"""Trusted local workflow. Only batch() return recipient data."""

from collections import defaultdict

from v5.graph import CASE, key
from v52.controls import OFF
from v55 import policy
from v83 import integration
from v85 import review
from v86 import acquisition, planning
from v86 import workflow as prior

from . import evidence, finance, integrity


def inspect(
    rows,
    *,
    now,
    receipts=(),
    records=(),
    registry=None,
    trusted=None,
    snapshot=None,
    batch_id=None,
):
    """Evaluate the graph, rebuild only authorized paths and then reconcile amounts."""
    op = {"case_key": key(rows[0][CASE]), **integration.evaluate_case(rows)}
    case = review.validate_case(rows, op)
    matches = integrity.compare(
        case, snapshot, batch=batch_id, now=now, trusted=trusted
    )
    checked = evidence.decide(rows, case, receipts, now=now, trusted=trusted)
    active = {k for k in finance.FIELDS if op["decisions"][k] != OFF}
    inputs = finance.ingest(records, registry=registry, now=now, trusted=trusted)
    for (cid, k, eid), group in inputs.items():
        if (
            cid != case.graph.case
            or k not in active
            or not case.graph.one(eid)
            or not any(
                p and case.index[p[-1]].eid == eid
                for p in checked["details"][k]["citations"]
            )
            or any(
                r.revision != case.graph.revision
                or r.as_of_ns != case.graph.one(eid).time
                for r, _ in group
            )
        ):
            raise ValueError("Unbound monetary target")
    monetary = finance.reconcile(case, checked, active, inputs, registry)
    decisions = checked["decisions"].copy()
    for k, item in monetary.items():
        if matches.get(k) is False and item["state"] != "conflict":
            item["state"] = "export_mismatch"
    # Keep the raw result for audit. Contradictions never authorize release.
    exceptions = set()
    for k in decisions:
        if matches.get(k) is False or monetary.get(k, {}).get("state") == "conflict":
            exceptions.add(k)
            if decisions[k] in integrity.BINARY:
                decisions[k] = policy.UNK
    # The export-check profile requires its own authenticated comparison.
    # This is separate from a reviewer's log-scoped technical indicators.
    verified = {
        k: v
        for k, v in decisions.items()
        if v in integrity.BINARY
        and matches.get(k)
        and (k not in monetary or monetary[k]["state"] == "corroborated")
    }
    issues = defaultdict(list)
    system = defaultdict(list)
    kept = []
    resolved = set()
    for item in review.tasks(case, op):
        k = item["code"]
        if item["action"] == "verify_independent_source":
            state = monetary[k]["state"]
            if state != "corroborated":
                system[k].append(item["source"])
                if state == "conflict":
                    issues[k].append("finance_conflict")
                    kept.append(item)
            continue
        if (
            k in checked["approved"]
            and decisions[k] in integrity.BINARY
            and item["source"] in {"coverage", "link_register", "call_log", "dispatch"}
        ):
            resolved.add(k)
            continue
        kept.append(item)
        issues[k].append(item["source"])
    for k in sorted(exceptions):
        if matches.get(k) is False:
            issues[k].append("export_mismatch")
            kept.append(
                {
                    "task": key("mismatch", case.graph.revision, k),
                    "code": k,
                    "source": "export_mismatch",
                    "action": "reconcile",
                    "target": k,
                    "anchors": [],
                    "index": 1,
                }
            )
    pairs = defaultdict(set)
    sources = {}
    for task in kept:
        pairs[task["code"]].add(task["task"])
        sources[task["task"]] = task["source"]
    flags = {k for k in pairs if op["rules"][k]["screen"] or k in exceptions}
    work = {"pairs": dict(pairs), "flags": flags, "sources": sources}
    return {
        "case": case,
        "operator": op,
        "checked": checked,
        "decisions": decisions,
        "monetary": monetary,
        "source_queue": dict(system),
        "exceptions": dict(issues),
        "verified_export": verified,
        "integrity": matches,
        "work": work,
        "entries": kept,
        "resolved": sorted(resolved),
        "legal_verdict": None,
        "routes": {k: prior.route(case, k) for k in case.record["pending"]},
    }


def audit_batch(
    logs,
    *,
    now,
    records=(),
    receipts=(),
    registry=None,
    trusted=None,
    snapshots=(),
    batch_id=None,
):
    """Run on pre-authorized cases. Evidence cannot move between applications."""
    amounts = defaultdict(list)
    proofs = defaultdict(list)
    manifest = {}
    for item in records:
        amounts[item.case].append(item)
    for doc in receipts:
        proofs[doc.request.case].append(doc)
    for snapshot in snapshots:
        if snapshot.case in manifest:
            raise ValueError("Duplicate snapshot")
        manifest[snapshot.case] = snapshot
    if not (set(amounts) | set(proofs) | set(manifest)) <= logs.keys():
        raise ValueError("Evidence outside assigned scope")
    private = {}
    for cid, rows in logs.items():
        result = inspect(
            rows,
            now=now,
            receipts=proofs[cid],
            records=amounts[cid],
            registry=registry,
            trusted=trusted,
            snapshot=manifest.get(cid),
            batch_id=batch_id,
        )
        if cid != result["case"].graph.case:
            raise ValueError("Detached batch key")
        private[cid] = result
    return private


def _project(result, paid):
    """Only called for a full, derived-data auditor. Do not expose scoped receipts."""
    cards = prior._visible_cards(result, paid)
    return {
        "cards": cards,
        "technical_only": True,
        "decisions": result["decisions"],
        "finance_pending": sorted(result["source_queue"]),
        "source_conflicts": sorted(
            k for k, m in result["monetary"].items() if m["state"] == "conflict"
        ),
        "integrity_disagreements": sorted(
            k for k, v in result["integrity"].items() if not v
        ),
        "conditional_rules": sorted(result["checked"]["proposals"]),
        "property_only": sorted(result["checked"]["property_only"]),
        "matched_export_rules": sorted(result["verified_export"]),
    }


def batch(
    logs,
    assignments,
    *,
    now,
    budget,
    goal="cases",
    opening=0,
    prices=None,
    subscriptions=None,
    source_budget=0,
    models=None,
    **facts,
):
    """Trusted operator must supply provisioned grants and independent trust callbacks."""
    if not assignments:
        return {"kind": "withheld"}
    chosen = {}
    subjects = set()
    for a in assignments:
        cid = a.audience.grant.case
        if cid not in logs or cid in chosen:
            return {"kind": "withheld"}
        permission = prior.level(logs[cid], a, now)
        if permission != "detailed":
            if permission == "checklist" and len(assignments) == 1:
                return prior.present(logs[cid], a, now=now, budget=0)
            return {"kind": "withheld"}
        chosen[cid] = logs[cid]
        subjects.add(a.audience.subject)
    if len(subjects) != 1:
        return {"kind": "withheld"}
    internal = audit_batch(chosen, now=now, **facts)
    work = {key(cid): r["work"] for cid, r in internal.items()}
    paid, stats = planning.plan(
        work, budget=budget, opening=opening, prices=prices, goal=goal
    )
    plans = finance.plans(
        internal.values(), prices=subscriptions or {}, budget=source_budget
    )
    worklists = []
    folds = acquisition.partitions(logs) if models else {}
    for i, (cid, r) in enumerate(internal.items()):
        access = assignments[i]
        proposal = None
        if models and access.sources and r["entries"]:
            proposal = acquisition.recommend(
                logs[cid],
                models[folds[key(cid)]],
                prices=dict.fromkeys(access.sources, 1),
                remaining=1,
                attempted=(),
            )
        worklists.append(
            {
                "assignment": i + 1,
                **_project(r, paid),
                "next_archive": proposal[0] if proposal else None,
            }
        )
    return {
        "kind": "batch",
        "technical_only": True,
        "manual_schedule": stats,
        "source_plan_if_all_match": plans[0],
        "cheapest_case_plan_if_all_match": finance.cheapest_clearance(plans),
        "worklists": worklists,
    }


def assist(rows, access, model, *, now, budget, attempted, fetch, trusted, prices):
    """A new archive response always needs a new grant check and fresh receipts."""
    if prior.level(rows, access, now) != "detailed":
        return {"public": prior.present(rows, access, now=now, budget=0), "spent": 0}
    result = acquisition.acquire(
        rows,
        model,
        remaining=budget,
        attempted=attempted,
        prices={s: prices[s] for s in access.sources if s in prices},
        fetch=fetch,
        trusted=trusted,
        now=now,
    )
    view = batch(
        {access.audience.grant.case: result["rows"]},
        [access],
        now=now,
        budget=budget - result["spent"],
    )
    if view["kind"] == "batch":
        view["requires_reconciliation"] = result.get("review_changes", [])
        view["archive_status"] = result["status"]
    return {**result, "public": view}
