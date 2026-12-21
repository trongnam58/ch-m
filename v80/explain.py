"""Scoped retrieval and a closed vocabulary for optional language proposals."""

import re
from functools import lru_cache

from v5.graph import clause_index, key
from v55.mapping import describe
from v60.policy import Grant
from v65.intent import decide

from .core import STABLE, certificate, minimal


@lru_cache(maxsize=1)
def catalog():
    return describe()


def policy_context(code):
    info = catalog()[code]
    root = info["clause"]
    nodes = clause_index()
    refs = sorted(
        {target for edge, target in info["references"] if edge == "REFERS_TO"}
    )

    def concepts(clause):
        return sorted(
            {
                value.removeprefix("Concept:")
                for edge, value in nodes[clause]["links"]
                if edge == "MENTIONS"
            }
        )

    return {
        "clause": root,
        "concepts": concepts(root),
        "references": refs,
        "linked_concepts": {n: concepts(n) for n in refs if n in nodes},
        "related_rules": sorted(
            r
            for r, m in catalog().items()
            if r != code and m["clause"] in [root, *refs]
        ),
        "technical_only": True,
        "source": info["citation"],
        "observation": info["observed"],
        "missing": info["missing"],
        "quantifier": info["quantifier"],
    }


def _level(case, code, grant):
    if (
        not isinstance(grant, Grant)
        or code not in catalog()
        or not isinstance(grant.events, frozenset)
        or not all(type(e) is str for e in grant.events)
    ):
        return None
    return grant.level(case.graph.case)


def release_plan(case, code, grant):
    """Private count for access planning. No identifiers are returned or granted."""
    if _level(case, code, grant) != "P2":
        return {"kind": "withheld"}
    try:
        plans = minimal(case.paths(code), {e.eid for e in case.allowed(grant)})
    except OverflowError:
        return {"kind": "limit"}
    if not plans:
        return {"kind": "unavailable"}
    return {"kind": "access", "minimum": len(plans[0]), "alternatives": len(plans)}


def project(case, code, grant):
    level = _level(case, code, grant)
    if not level:
        return {"kind": "withheld"}
    state = case.record["decisions"][code]
    packet = {
        "kind": "status",
        "rule": code,
        "status": state,
        "policy": policy_context(code),
        "legal_verdict": None,
    }
    # P0 and P1 are deliberately restricted to the technical state and public KG.
    if level != "P2":
        return packet
    groups = case.paths(code)
    if not groups:
        return packet
    aliases = {
        e.eid: {"ref": f"E{i}", "activity": e.act}
        for i, e in enumerate(case.allowed(grant), 1)
        if not case.graph.issue(e)
    }
    chosen = []
    for group in groups:
        options = [p for p in group if p and set(p) <= aliases.keys()]
        if not options:
            return packet
        path = min(options, key=lambda p: (len(p), [aliases[x]["ref"] for x in p]))
        chosen.append([aliases[e] for e in path])
    stable = certificate(case.graph, code, state)
    return dict(
        packet,
        kind="exact",
        evidence=chosen,
        scope=STABLE[state] if stable else "recorded_only",
    )


def answer(case, question, grant):
    ids = re.findall(r"\bR[0-9]+\b", question.upper())
    if len(ids) != 1 or not _level(case, ids[0], grant):
        return {"kind": "withheld"}
    intent = decide(question).kind
    if intent == "unknown":
        return {"kind": "withheld"}
    view = project(case, ids[0], grant)
    if intent == "exact":
        return view if view["kind"] == "exact" else {"kind": "withheld"}
    # No arbitrary fragments of a path or record, even on a diagnostic question.
    return {
        "kind": "status",
        "rule": ids[0],
        "policy": view["policy"],
        "status": view["status"],
        "legal_verdict": None,
    }


def schema(packet):
    """An optional model may select emphasis, never invent text or evidence."""
    ctx = packet["policy"]
    choices = {
        "clause": [ctx["clause"]],
        "concept": ctx["concepts"] or ["none"],
        "fact": [key(packet)],
        "status": [packet["status"]],
        "focus": ["observation", "missing"],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(choices),
        "properties": {k: {"type": "string", "enum": v} for k, v in choices.items()},
    }


def render(packet, proposal=None):
    """Only trusted project()/answer() packets enter here. No model prose is relayed."""
    if packet.get("kind") not in ("status", "exact"):
        return {"kind": "withheld"}
    fields = schema(packet)["properties"]
    valid = (
        type(proposal) is dict
        and proposal.keys() == fields.keys()
        and all(
            type(proposal[k]) is str and proposal[k] in field["enum"]
            for k, field in fields.items()
        )
    )
    focus = proposal["focus"] if valid else "observation"
    return dict(
        packet,
        mode="constrained" if valid else "local",
        verified=valid,
        concept=proposal["concept"] if valid else None,
        sentence=packet["policy"][focus],
    )
