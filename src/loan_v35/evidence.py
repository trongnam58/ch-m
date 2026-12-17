"""Each certificate is scoped to one trigger. Incomplete rows cannot prove conflict."""

from src.loan_v3.reasoning import CREATE, minimal_requests, timestamp
from src.loan_v32 import evidence as graph
from src.loan_v32 import sql
from src.loan_v32.evidence import (
    identifier,
    is_anchor,
    next_requests,
    normalize,
    score_text,
)

__all__ = [
    "assess",
    "compare",
    "identifier",
    "is_anchor",
    "normalize",
    "relational",
    "score_text",
]


def _key(e):
    return e.get("source"), e.get("version"), e["event_id"]


def _rows(events):
    rows = [
        dict(normalize(e), event_node=e.get("event_node") or f"row:{i}")
        for i, e in enumerate(events)
    ]
    if len({r["event_node"] for r in rows}) != len(rows):
        raise ValueError("Duplicate event nodes")
    if len({e.get("case_id") for e in rows} - {None}) > 1:
        raise ValueError("Expected one application")
    return rows


def _separate_assessments(rows, anchor, proof):
    """Resolve record links on the full evidence, then compare scored copies."""
    owner = anchor["offer_id"]
    if not owner or not anchor["time"] or "conflicting_score" not in proof["gaps"]:
        return
    creates = [
        e for e in rows if e["activity"] == CREATE and e["lifecycle"] == "complete"
    ]
    linked = {_key(e) for e in creates if e["event_id"] and e["offer_id"] == owner}
    # Distinct scores conflict only in the same identified record or at a
    # shared known instant. Missing timestamps must not form an equality key.
    by_record = {}
    by_instant = {}
    values = set()
    for e in creates:
        score = e["score"]
        if score is None or not (
            e["offer_id"] == owner
            or (not e["offer_id"] and (e["event_id"] == owner or _key(e) in linked))
        ):
            continue
        key = _key(e)
        if e["event_id"] and by_record.setdefault(key, score) != score:
            return
        if e["time"]:
            instant = (*key[:2], timestamp(e["time"]))
            if by_instant.setdefault(instant, score) != score:
                return
        values.add(score)
    if len(values) > 1:
        gaps = (set(proof["gaps"]) - {"conflicting_score"}) | {"assessment_selection"}
        proof["gaps"] = sorted(gaps)
        if not any(g.startswith("conflicting_") for g in gaps):
            proof.update(
                status="INSUFFICIENT",
                consistency="incomplete",
                signal=None,
                confirmed=None,
                owner_verified=False,
            )


def _request_plan(gaps):
    # Next action is deliberately separate from the full set of requirements.
    required = gaps - {"assessment_selection", "conflicting_time"}
    if "conflicting_time" in gaps:
        required.add("time")
    plans = minimal_requests(required)
    if "assessment_selection" not in gaps:
        return next_requests(required), plans
    full = [sorted([*plan, "assessment_history"]) for plan in (plans or [[]])]
    first = (
        next_requests(required)
        if required & {"lifecycle", "identity", "trigger", "conflicting_owner"}
        else [["assessment_history"]]
    )
    return first, full


def _certificate(rows, anchor, engine):
    owner = anchor["offer_id"]
    stop = timestamp(anchor["time"])
    prefix = [
        r
        for r in rows
        if not r["time"] or (stop is not None and timestamp(r["time"]) <= stop)
    ]
    # Other acceptances may supply known offer IDs, but cannot be merged on a bare ID.
    projected = []
    collisions = {}
    for r in prefix:
        if r is not anchor and is_anchor(r):
            if r["lifecycle"] != "complete":
                continue
            if (
                anchor["lifecycle"] == "complete"
                and anchor["event_id"]
                and _key(r) == _key(anchor)
            ):
                if owner and r["offer_id"] and r["offer_id"] != owner:
                    collisions.setdefault("conflicting_owner", set()).add(
                        r["event_node"]
                    )
                if r["time"] and stop is not None and timestamp(r["time"]) != stop:
                    collisions.setdefault("conflicting_time", set()).add(
                        r["event_node"]
                    )
            r = dict(r, activity="O_PreviousAcceptance")
        projected.append(r)
    related = {
        _key(e)
        for e in prefix
        if e["activity"] == CREATE
        and e["event_id"]
        and e["offer_id"] == owner
        and e["lifecycle"] in ("", "complete")
    }
    incomplete = [
        e
        for e in projected
        if e["activity"] == CREATE
        and not e["lifecycle"]
        and (
            (
                owner
                and (
                    e["offer_id"] == owner
                    or e["event_id"] == owner
                    or _key(e) in related
                )
            )
            or (anchor["event_id"] and _key(e) == _key(anchor))
        )
    ]
    reliable = [e for e in projected if e is anchor or e["lifecycle"] == "complete"]
    # An unconfirmed acceptance can request verification, but cannot by itself
    # establish that an otherwise unrelated event ID denotes this offer.
    uncertain = (
        anchor["lifecycle"] != "complete"
        and owner
        and not any(
            r is not anchor
            and r["activity"].startswith("O_")
            and r["offer_id"] == owner
            for r in reliable
        )
    )
    if uncertain:
        reliable = [dict(r, offer_id=None) if r is anchor else r for r in reliable]
    p = engine(reliable)
    _separate_assessments(reliable, anchor, p)
    refs = set(p["witnesses"])
    gaps = set(p["gaps"])
    if incomplete:
        gaps.add("lifecycle")
        refs.update(e["event_node"] for e in incomplete)
        if p["status"] != "CONFLICT":
            p.update(status="INSUFFICIENT", signal=None, consistency="incomplete")
        # There is a creation record, but it has not yet been verified.
        if any(e["offer_id"] == owner or e["event_id"] == owner for e in incomplete):
            gaps.discard("creation")
    if (
        uncertain
        and anchor["event_id"]
        and not any(r["activity"] == CREATE and _key(r) == _key(anchor) for r in prefix)
    ):
        gaps.discard("identity")
    if incomplete or uncertain or "assessment_selection" in gaps:
        p["requests"], p["minimal_requests"] = _request_plan(gaps)
    if collisions:
        gaps.update(collisions)
        refs.update(*collisions.values())
        p.update(
            status="CONFLICT",
            confirmed=None,
            owner_verified=False,
            consistency="conflict",
            signal=None,
            requests=[],
            minimal_requests=[],
        )
    p["gaps"] = sorted(gaps)
    p["witnesses"] = [r["event_node"] for r in prefix if r["event_node"] in refs]
    return p


def assess(events, semantic=None):
    rows = _rows(events)
    return [
        _certificate(rows, a, lambda subset: graph.assess(subset, semantic)[0])
        for a in rows
        if is_anchor(a)
    ] or graph.assess(rows, semantic)


def relational(events):
    rows = _rows(events)
    anchors = [e for e in rows if is_anchor(e)]
    if len(anchors) != 1:
        raise ValueError("SQL comparison requires one acceptance")
    return _certificate(rows, anchors[0], sql.check)


def compare(events):
    """Explain agreement on a single anchor, without treating either verifier as gold."""
    rows = [
        dict(e, event_node=e.get("event_node") or f"row:{i}")
        for i, e in enumerate(events)
    ]
    db = relational(rows)
    (kg,) = assess(rows)
    signed = (kg["status"], kg["confirmed"]) == (db["status"], db["confirmed"])
    left, right = set(kg["gaps"]), set(db["gaps"])
    core_reasons = sorted(k for k in left & right if k.startswith("conflicting_"))
    result = {
        "status_and_owner_agree": signed,
        "kg_only": sorted(left - right),
        "sql_only": sorted(right - left),
        "common_conflicts": core_reasons,
        "same_rows": set(kg["witnesses"]) == set(db["witnesses"]),
    }
    if kg["status"] == "INSUFFICIENT" or not signed:
        return result

    # A certificate is tested against the complete prefix first. A subset alone
    # cannot establish the absence of counterevidence.
    def proves(refs):
        if kg.get("trigger") not in refs:
            return False
        subset = [e for e in rows if e["event_node"] in refs]
        for p in (assess(subset)[0], relational(subset)):
            if p["status"] != kg["status"]:
                return False
            if p["status"] == "CONFLICT":
                if not set(core_reasons).intersection(p["gaps"]):
                    return False
            elif p["confirmed"] != kg["confirmed"]:
                return False
        return True

    for name, p in (("kg", kg), ("sql", db)):
        refs = set(p["witnesses"])
        enough = proves(refs)
        result[name] = {
            "sufficient": enough,
            "single_row_irredundant": enough
            and not any(proves(refs - {ref}) for ref in refs),
        }
    return result
