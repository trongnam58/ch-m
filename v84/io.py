"""Local operator I/O. Never accept grants, peer worlds or labels from a recipient."""

import json
from collections import Counter
from dataclasses import asdict

from v5.graph import catalog
from v60.policy import Grant

from .benchmark import families
from .grading import grade_family
from .legal import Context
from .service import Audience, Ledger, Scenario, Session, digest


def example():
    f = next(families())
    return {
        "audience": json.loads(json.dumps(asdict(f.viewer), default=sorted)),
        "queries": list(f.queries),
        "worlds": [asdict(w) for w in f.worlds],
    }


def template():
    """Synthetic schema example only. Leave all independent labels blank."""
    doc = example()
    for w in doc["worlds"]:
        w["expected"] = [
            {
                "status": None,
                "follow_up": None,
                "sources": [],
                "kind": None,
                "minimum": None,
                "proofs": [],
            }
            for _ in doc["queries"]
        ]
    return [doc]


def _set(value):
    if not isinstance(value, (list, frozenset)) or not all(
        type(x) is str and x.strip() for x in value
    ):
        raise ValueError("Expected individual identifiers")
    if len(value) != len(set(value)):
        raise ValueError("Repeated identifier")
    return frozenset(value)


def parse(doc):
    if (
        set(doc) != {"worlds", "audience", "queries"}
        or not doc["worlds"]
        or not doc["queries"]
    ):
        raise ValueError("Invalid request envelope")
    data = dict(doc["audience"])
    grant = dict(data.pop("grant"))
    if type(grant["case"]) is not str or not grant["case"]:
        raise ValueError("Missing case")
    grant["events"] = _set(grant["events"])
    for key in ("status", "evidence", "fields", "actor_ids"):
        if key in data:
            data[key] = _set(data[key])
    audience = Audience(grant=Grant(**grant), **data)
    queries = doc["queries"]
    if not all(
        isinstance(q, (tuple, list))
        and len(q) == 2
        and q[0] in catalog()
        and q[1] in ("explain", "status")
        for q in queries
    ):
        raise ValueError("Invalid query")
    worlds = []
    for w in doc["worlds"]:
        if set(w) - {"rows", "secret", "context", "expected"}:
            raise ValueError("Unknown scenario field")
        context = w.get("context")
        worlds.append(
            Scenario(
                w["rows"],
                w.get("secret"),
                Context(**context) if context is not None else None,
            )
        )
    return audience, worlds, queries


def run_request(doc, path):
    if not str(path).strip() or str(path) == ":memory:":
        raise ValueError("Persistent ledger required")
    audience, worlds, queries = parse(doc)
    db = Ledger(path)
    try:
        s = Session(worlds, audience, db)
        return [s.ask(*q) for q in queries]
    finally:
        db.close()


def evaluate(docs, *, records=None):
    """Private paired evaluation only. Gold never enters a release or candidate."""
    if not isinstance(docs, list) or not docs:
        raise ValueError("Provide independently annotated families")
    seen = set()
    summary = Counter(
        families=0,
        queries=0,
        matched=0,
        wrong_technical=0,
        wrong_scope=0,
        over_withheld=0,
        over_released=0,
        wrong_proof=0,
        secret_lost=0,
        nonuniform=0,
        exact_expected=0,
        exact_matched=0,
    )
    summary.update(
        dict.fromkeys(
            (
                "wrong_public_status",
                "wrong_public_policy",
                "wrong_packet",
                "unauthorized_fields",
                "status_drift",
                "public_content_error",
                "public_assessed",
                "scope_assessed",
                "privacy_failure",
                "matched_and_safe",
            ),
            0,
        )
    )
    for doc in docs:
        a, worlds, questions = parse(doc)
        key = digest([a.grant.case, sorted(digest(w.rows) for w in worlds), questions])
        if key in seen:
            raise ValueError("Repeated family")
        seen.add(key)
        counts, observations = grade_family(
            a, worlds, questions, [w.get("expected") for w in doc["worlds"]]
        )
        summary.update(counts)
        if records is not None:
            records.extend(dict(item=a.grant.case, **o) for o in observations)
    return summary
