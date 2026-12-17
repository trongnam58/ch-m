"""Validate the frozen legal KG and independent guard oracles before screening."""

import re
from dataclasses import replace
from math import isfinite

from src.evaluation import loan_counterfactual as legacy
from src.evaluation import loan_inventory
from src.kg import loan_workflow as wf
from src.loan_v3 import common

from . import PROTOCOL

KG = common.ROOT / "data/processed/loan_policy_2008_48.json"


def mentions(text, terms):
    """Longest match first. Break equal-length overlaps lexically."""
    filled = []
    found = set()
    for term in sorted(set(terms), key=lambda t: (-len(t), t.casefold(), t)):
        for m in re.finditer(r"\b" + re.escape(term) + r"s?\b", text, re.IGNORECASE):
            if not any(m.start() < end and start < m.end() for start, end in filled):
                filled.append(m.span())
                found.add(term)
    return found


def audit(kg):
    components, _ = loan_inventory.component_index(kg)
    drafts = common.read(common.ROOT / "configs/loan_components.json")
    actual = {(clause, d["id"]) for clause, items in components.items() for d in items}
    expected = {(d["clause"], d["id"]) for d in drafts}
    if actual != expected or len(expected) != len(drafts):
        raise ValueError(
            f"Missing or ambiguous component quotes or catalog drift: {sorted(expected - actual)}"
        )
    nodes = kg["policy"]["nodes"]
    terms = {n["props"]["term"]: n["id"] for n in nodes if "term" in n["props"]}
    canonical = {
        (n["id"], terms[t])
        for n in nodes
        if n["label"] in ("Article", "Paragraph")
        and n["props"].get("text")
        and n["id"].split("(")[0] != "Art3"
        for t in mentions(n["props"]["text"], terms)
    }
    links = [
        (e["source"], e["target"])
        for e in kg["policy"]["edges"]
        if e["type"] == "MENTIONS"
    ]
    if set(links) != canonical or len(links) != len(canonical):
        raise ValueError("Non-canonical or duplicate MENTIONS edges")
    return {
        "components": len(actual),
        "mentions": len(canonical),
        "terms": len(terms),
        "mentions_sha256": common.key(sorted(canonical)),
    }


def reference(rule, events, complete):
    """Guard evaluation is independent of the symbolic engine's OPS table."""
    if not rule.guard:
        return legacy.reference(rule, events, complete)
    attr, op, bound = rule.guard
    left = [e for e in events if e[wf.ACT] == rule.a]
    if len(left) != 1:
        raise ValueError("Expected a single synthetic trigger")
    val = left[0].get(attr)
    if isinstance(bound, (str, bool)):
        if type(val) is not type(bound) or (isinstance(val, str) and not val.strip()):
            return "BASELESS"
    elif type(val) not in (float, int) or not isfinite(val):
        return "BASELESS"
    accepted = {
        "<=": lambda: val <= bound,
        ">": lambda: val > bound,
        "==": lambda: val == bound,
    }[op]()
    # Preserve legacy temporal semantics by replacing just the guard with a boolean.
    normalized = [
        dict(e, oracle_guard=accepted) if e[wf.ACT] == rule.a else e for e in events
    ]
    return legacy.reference(
        replace(rule, guard=("oracle_guard", "==", True)), normalized, complete
    )


def boundary_check():
    from .screen import evaluate

    rule = wf.plans(wf.compile_catalog(), "evidence_probes")["fee"]
    checked = []
    for value in PROTOCOL["synthetic"]["fee_boundaries"]:
        events = [{wf.ACT: rule.a, rule.guard[0]: value}]
        expected = reference(rule, events, True)
        actual = evaluate(wf.Application(events), rule, "either")["label"]
        if expected != actual:
            raise ValueError("Fee boundary oracle disagreement")
        checked.append([value, actual])
    return checked
