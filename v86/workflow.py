"""Trusted, offline operator flow. Only present() is a recipient projection."""

from dataclasses import dataclass

from research.bpic85_review.diagnostics import static_route
from v5.graph import catalog, key
from v55 import policy
from v80.core import Case
from v83 import integration
from v84.legal import reach, typed_edges
from v84.service import Audience
from v85 import review

from . import acquisition, evidence, planning


@dataclass(frozen=True)
class Access:
    audience: Audience
    # This extra grant explicitly permits inferences from task content, presence,
    # count, relative order and position in the local log.
    derived: bool = False
    sources: frozenset[str] = frozenset()


def level(rows, access, now):
    if type(access) is not Access or type(access.audience) is not Audience:
        return None
    viewer = access.audience
    if (
        type(now) is not int
        or not rows
        or not viewer.evidence
        or viewer.mode != "permitted"
        or "activity" not in viewer.fields
        or type(viewer.subject) is not str
        or not viewer.subject.strip()
        or not all(viewer.valid(k, now) for k in viewer.evidence)
        or type(access.derived) is not bool
        or type(access.sources) is not frozenset
        or not access.sources <= set(acquisition.replay.SOURCES)
    ):
        return None
    c = Case(rows)
    actors = {str(e["org:resource"]) for e in rows if e.get("org:resource") is not None}
    if viewer.grant.level(c.graph.case) != "P2" or actors & (
        viewer.actor_ids | {viewer.subject}
    ):
        return None
    if not access.derived:
        return "checklist"
    if (
        viewer.fields != {"activity", "lifecycle", "predicate"}
        or viewer.evidence != catalog().keys()
        or not c.graph.ids
        or not set(c.graph.ids) <= viewer.grant.events
        or any(not e.eid or c.graph.one(e.eid) is not e for e in c.graph.events)
    ):
        return None
    return "detailed"


def references(code):
    return sorted(reach(catalog()[code].clause, typed_edges(), "kg"))


def route(case, code):
    pair = review.projection(case, code)
    if not pair:
        return None
    item = review.verify_proposal(case, code, static_route(*pair))
    return item["source"]


def inspect(
    rows, *, assertions=(), allowed_sources=None, receipts=(), trusted=None, now
):
    """Do not pass the resulting private record to a recipient or an LLM."""
    cid = Case(rows).graph.case
    op = {
        "case_key": key(cid),
        **integration.evaluate_case(
            rows, assertions=assertions, allowed_sources=allowed_sources
        ),
    }
    case = review.validate_case(rows, op)
    work = planning.jobs(case, op)
    checked = {"decisions": op["decisions"], "applied": {}, "legal_verdict": None}
    if receipts:
        if not callable(trusted):
            raise ValueError("Missing independent register verification")
        checked = evidence.recheck(rows, receipts, now=now, trusted=trusted)
    entries = []
    for item in review.tasks(case, op):
        k = item["code"]
        # Do not retire finance checks, disagreements or conflict work.
        if (
            k in checked["applied"]
            and checked["decisions"][k] != policy.UNK
            and item["source"] in {"coverage", "link_register", "call_log"}
        ):
            work["pairs"][k].discard(item["task"])
            if not work["pairs"][k]:
                del work["pairs"][k]
                work["flags"].discard(k)
            continue
        entries.append(item)
    return {
        "case": case,
        "operator": op,
        "checked": checked,
        "entries": entries,
        "work": work,
        "routes": {k: route(case, k) for k in case.record["pending"]},
    }


def _visible_cards(result, paid):
    cid = result["operator"]["case_key"]
    cards = []
    for q, members in review.group_tasks(result["entries"]).items():
        if (cid, q) not in paid:
            continue
        codes = sorted({item["code"] for item in members})
        source = members[0]["source"]
        cards.append(
            {
                "rules": codes,
                "action": review.ACTIONS.get(source, "Đối soát thủ công"),
                "evidence_source": source,
                "references": sorted({ref for k in codes for ref in references(k)}),
                "screened": sorted(set(codes) & result["work"]["flags"]),
                "suggested_for": [
                    k for k in codes if result["routes"].get(k) == source
                ],
                "anchors": sorted({i for item in members for i in item["anchors"]}),
            }
        )
    # Never use private revisions or event hashes to break recipient-visible ties.
    return sorted(
        cards,
        key=lambda c: (
            -len(c["screened"]),
            -len(c["suggested_for"]),
            c["rules"],
            c["evidence_source"],
            c["anchors"],
        ),
    )


def present(
    rows,
    access,
    *,
    now,
    budget,
    opening=0,
    goal="cases",
    model=None,
    prices=None,
    acquisition_budget=0,
    attempted=(),
    **verified,
):
    permission = level(rows, access, now)
    if not permission:
        return {"kind": "withheld"}
    if permission == "checklist":
        # This projection depends only on the public catalogue and the grant.
        return {
            "kind": "checklist",
            "technical_only": True,
            "rules": [
                {"rule": k, "references": references(k)}
                for k in sorted(access.audience.evidence)
            ],
        }
    result = inspect(rows, now=now, **verified)
    cid = result["operator"]["case_key"]
    paid, stats = planning.plan(
        {cid: result["work"]}, budget=budget, opening=opening, prices=prices, goal=goal
    )
    source = None
    if model and acquisition_budget:
        proposal = acquisition.recommend(
            rows,
            model,
            prices=dict.fromkeys(access.sources, 1),
            remaining=acquisition_budget,
            attempted=attempted,
        )
        if proposal:
            source = proposal[0]
    return {
        "kind": "worklist",
        "technical_only": True,
        "cards": _visible_cards(result, paid),
        "schedule": stats,
        "next_archive": source,
        "decisions": result["checked"]["decisions"],
        "remaining_tasks": len({m["task"] for m in result["entries"]}) - len(paid),
    }


def batch(logs, assignments, *, now, budget, goal, opening=0, prices=None):
    """One auditor and one budget. Exclude restricted lists from optimization entirely."""
    if not assignments:
        return {"kind": "withheld"}
    records = {}
    subjects = set()
    for i, access in enumerate(assignments):
        cid = access.audience.grant.case
        if cid not in logs or level(logs[cid], access, now) != "detailed":
            return {"kind": "withheld"}
        subjects.add(access.audience.subject)
        uid = key(cid)
        if uid in records or len(subjects) > 1:
            return {"kind": "withheld"}
        records[uid] = (i, inspect(logs[cid], now=now))
    paid, stats = planning.plan(
        {uid: r["work"] for uid, (_, r) in records.items()},
        budget=budget,
        goal=goal,
        opening=opening,
        prices=prices,
    )
    return {
        "kind": "batch",
        "technical_only": True,
        "schedule": stats,
        "worklists": [
            {"assignment": i + 1, "cards": cards}
            for i, r in records.values()
            if (cards := _visible_cards(r, paid))
        ],
    }


def assist(rows, access, model, *, now, budget, attempted, fetch, trusted, prices):
    """Private one-query operator API. The recipient only gets the 'public' field."""
    if level(rows, access, now) != "detailed":
        return {"public": present(rows, access, now=now, budget=0), "spent": 0}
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
    # Newly supplied events may require more rights. Never return their existence
    # or summary to a user whose grant no longer covers the revised view.
    revised = result["rows"]
    view = present(revised, access, now=now, budget=budget - result["spent"])
    if view["kind"] == "worklist":
        view["requires_reconciliation"] = result.get("review_changes", [])
        view["archive_status"] = result["status"]
    return {**result, "public": view}
