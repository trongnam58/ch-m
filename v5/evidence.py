"""Provenance, independent register validation, and scoped minimum evidence requests."""

import json
from dataclasses import replace
from decimal import Decimal
from types import MappingProxyType

from .feedback import bind_fact, normalize_fact, validate_reply
from .graph import (
    ACCEPT,
    CREATE,
    check_link,
    identifier,
    key,
    sha,
    text,
)

LINK = "OfferID"
FIELDS = {
    CREATE: (
        "OfferedAmount",
        "MonthlyCost",
        "NumberOfTerms",
        "CreditScore",
        "Selected",
    ),
    "A_Create Application": ("case:RequestedAmount", "case:ApplicationType"),
}
FACT_KEYS = {"case", "event", "field", "value", "document"}
REPLY_KEYS = FACT_KEYS | {"revision", "reviewer"}


def no_duplicates(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate JSON key")
    return obj


def parse_json(data):
    return json.loads(data, object_pairs_hook=no_duplicates, parse_float=Decimal)


def require_texts(body, fields):
    if any(not text(body[k]) or body[k] != text(body[k]) for k in fields):
        raise ValueError("Missing or noncanonical evidence reference")


def binding(register, fact):
    if not register or not fact:
        return None
    return {
        "issuer": register.issuer,
        "commitment": bind_fact(register.source, register.issuer, fact),
    }


class Register:
    """Trusted by explicit operator pin. A checksum alone cannot attest independence."""

    def __init__(self, source, issuer, facts):
        if (
            not identifier(issuer)
            or issuer != identifier(issuer)
            or not identifier(source)
            or source != identifier(source)
            or not isinstance(facts, list)
            or not facts
        ):
            raise ValueError("Invalid register")
        self.source = source
        self.issuer = issuer
        mapping = {}
        for f in facts:
            if not isinstance(f, dict) or set(f) != FACT_KEYS:
                raise ValueError("Invalid fact")
            f = normalize_fact(f)
            address = (f["case"], f["event"], f["field"])
            if address in mapping:
                raise ValueError("Conflicting or duplicate register fact")
            mapping[address] = MappingProxyType(dict(f))
        self.facts = MappingProxyType(mapping)
        self.digest = key(source, issuer, [dict(mapping[k]) for k in sorted(mapping)])

    @classmethod
    def load(cls, path, pin):
        raw = path.read_bytes()
        if sha(raw) != pin:
            raise ValueError("Independent register hash mismatch")
        body = parse_json(raw)
        if not isinstance(body, dict) or set(body) != {"source", "issuer", "facts"}:
            raise ValueError("Invalid register schema")
        reg = cls(**body)
        reg.digest = pin
        return reg

    def match(self, g, event, field):
        if self.source != g.source:
            raise ValueError("Register belongs to another export")
        return self.facts.get((g.case, event, field))


def missing(e, field):
    return e.values.get(field) is None or (field == LINK and not e.owner)


def can_confirm(g, e):
    return (
        e.act == ACCEPT
        and e.owner
        and not g.issue(e, True)
        and sum(x.time is None or x.time <= e.time for x in g.members(CREATE)) > 1
        and not any(x["event"] == e.eid and x["field"] == LINK for x in g.changes)
        and not check_link(g, e, e.owner, confirm=True)
    )


def apply(g, reply, register, *, automatic=False):
    """Stage one fact on the private immutable revision. Publication is handled by run."""
    if not register or not isinstance(reply, dict):
        raise ValueError("Independent evidence and submission required")
    if reply.get("revision") != g.revision or reply.get("case") != g.case:
        raise ValueError("Stale or wrong case")
    if not identifier(reply.get("event")) or not identifier(reply.get("field")):
        raise ValueError("Missing feedback target")
    f = register.match(g, reply["event"], reply["field"])
    if not f:
        raise ValueError("Missing independent fact")
    if automatic:
        if (
            set(reply) != REPLY_KEYS
            or reply["reviewer"] != "auto"
            or normalize_fact({k: reply[k] for k in FACT_KEYS}) != dict(f)
        ):
            raise ValueError("Invalid automatic fact")
    else:
        reply = validate_reply(reply, g.source, register.issuer, f)
    e = g.one(f["event"])
    field = f["field"]
    confirm = bool(
        e
        and not automatic
        and field == LINK
        and e.owner == f["value"]
        and can_confirm(g, e)
    )
    if not e or g.issue(e) or (not missing(e, field) and not confirm):
        raise ValueError("Need unique, valid event and missing field")
    if field == LINK:
        if issue := check_link(g, e, f["value"], confirm=confirm):
            raise ValueError(issue)
    elif automatic or field not in FIELDS.get(e.act, ()):
        raise ValueError("Attribute outside scope")
    entry = reply | {
        "operation": "corroborate" if confirm else "supplement",
        "issuer": register.issuer,
        "fact_sha256": bind_fact(g.source, register.issuer, f),
    }
    revision = key(g.revision, entry)
    changed = (
        e
        if confirm
        else replace(e, values=MappingProxyType(dict(e.values) | {field: f["value"]}))
    )
    return g._make(
        g.case,
        g.source,
        revision,
        [changed if x is e else x for x in g.events],
        (*g.changes, MappingProxyType(entry)),
    )


COST = {
    "log_coverage": 2,
    "offer_file": 2,
    "link_register": 2,
    "call_record": 1,
    "call_content": 1,
    "transcript": 2,
    "event_audit": 1,
    "chronology": 1,
    "lifecycle": 1,
    "refusal_coverage": 2,
    "conflict": 2,
}


def plan(panel):
    """Minimum union under the configured costs. Scope all documents within this case."""
    demands = []
    required = set()
    for code, row in panel.items():
        for d in row["anchors"]:
            uid = d["anchor"] or code
            subject = d["owner"] or uid
            docs = set()
            for need in d["requests"]:
                if need == "contact":
                    continue
                if need in {"refusal_coverage", "log_coverage"}:
                    target = "case"
                elif need in {"offer_file", "link_register", "conflict"}:
                    target = subject
                else:
                    target = uid
                docs.add((need, target))
            alternatives = []
            if "contact" in d["requests"]:
                alternatives = [
                    {("transcript", uid)},
                    {("call_record", uid), ("call_content", uid)},
                ]
            if not docs and not alternatives:
                continue
            options = [docs | x for x in alternatives] or [docs]
            demands.append((code, uid, options, d["requests"]))
            required.update(docs)

    def cost(group):
        return sum(COST[kind] for kind, _ in group)

    # Only R12 has a choice. Its alternatives are disjoint across activation IDs
    # and no other rule requests those document types, so local minima compose.
    chosen = set(required)
    tasks = []
    baseline = 0
    for code, uid, options, needs in demands:
        selected = min(options, key=lambda s: (cost(s - chosen), len(s), sorted(s)))
        chosen.update(selected)
        baseline += min(map(cost, options))
        tasks.append(
            {
                "rule": code,
                "requirements": needs,
                "external_manual": any(
                    n not in {"link_register", "offer_file"} for n in needs
                ),
                "anchor": uid,
                "selected": sorted(selected),
                "alternatives": [sorted(s) for s in options],
            }
        )
    return {
        "demands": tasks,
        "documents": sorted(chosen),
        "independent_cost": baseline,
        "joint_cost": cost(chosen),
        "unit": "assumed retrieval cost",
    }
