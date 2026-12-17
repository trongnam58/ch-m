"""Provenance-aware technical signals. Gold validation uses a separate implementation."""

from itertools import combinations

from src.loan_v3.reasoning import CREATE, timestamp
from src.loan_v32 import evidence as graph
from src.loan_v32 import sql
from src.loan_v32.evidence import identifier, is_anchor, normalize, score_text

__all__ = [
    "assess",
    "compare",
    "identifier",
    "is_anchor",
    "normalize",
    "relational",
    "score_text",
]


def scope(e):
    return e.get("source"), e.get("version")


def _assessments(rows, anchor, proof):
    """Different assessments have no implicit temporal or revision precedence."""
    cutoff = timestamp(anchor["time"])
    owner = anchor["offer_id"]
    if not owner or cutoff is None or "conflicting_score" not in proof["gaps"]:
        return
    values = [
        e
        for e in rows
        if e["activity"] == CREATE
        and e["lifecycle"] == "complete"
        and e["score"] is not None
        and e["time"]
        and timestamp(e["time"]) <= cutoff
    ]
    keys = {
        (scope(e), e["event_id"])
        for e in values
        if e["offer_id"] == owner and e["event_id"]
    }
    related = [
        e
        for e in values
        if e["offer_id"] == owner
        or (
            not e["offer_id"]
            and (e["event_id"] == owner or (scope(e), e["event_id"]) in keys)
        )
    ]
    pairs = [(a, b) for a, b in combinations(related, 2) if a["score"] != b["score"]]
    if not pairs or any(
        scope(a) == scope(b)
        and (
            timestamp(a["time"]) == timestamp(b["time"])
            or a["event_id"]
            and a["event_id"] == b["event_id"]
        )
        for a, b in pairs
    ):
        return
    gaps = (set(proof["gaps"]) - {"conflicting_score"}) | {"assessment_selection"}
    proof["gaps"] = sorted(gaps)
    if not any(k.startswith("conflicting_") for k in gaps):
        proof.update(
            status="INSUFFICIENT",
            consistency="incomplete",
            signal=None,
            confirmed=None,
            owner_verified=False,
            requests=[["assessment_history"]],
            minimal_requests=[["assessment_history"]],
        )


def assess(events, semantic=None):
    rows = [normalize(e) for e in events]
    answers = graph.assess(rows, semantic)
    for p in answers:
        for i, a in enumerate(rows):
            if is_anchor(a) and (a.get("event_node") or f"row:{i}") == p.get("trigger"):
                _assessments(rows, a, p)
                break
    return answers


def relational(events):
    rows = [normalize(e) for e in events]
    result = sql.check(rows)
    _assessments(rows, next(e for e in rows if is_anchor(e)), result)
    return result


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
