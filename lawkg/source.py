"""The six clauses as the policy graph holds them, with definitions and citing clauses."""

import json
from functools import cache
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "data" / "processed" / "loan_policy_2008_48.json"
CLAUSES = ("Art5(1)", "Art6(1)", "Art8(1)", "Art8(2)", "Art11(1)", "Art14(1)")


class Clause(NamedTuple):
    id: str
    text: str
    definitions: dict[str, str]
    cited_by: dict[str, str]  # clauses that refer to this one and may limit or replace it


@cache
def policy() -> dict:
    return json.loads(POLICY.read_text(encoding="utf-8"))


def activities() -> tuple[str, ...]:
    return tuple(policy()["activities"])


def clause(name: str) -> Clause:
    graph = policy()["policy"]
    props = {n["id"]: n["props"] for n in graph["nodes"]}
    article = name.split("(")[0]
    terms = [e["target"] for e in graph["edges"] if e["type"] == "MENTIONS" and e["source"] == name]
    citing = [
        e["source"] for e in graph["edges"] if e["type"] == "REFERS_TO" and e["target"] in (name, article)
    ]
    return Clause(
        name,
        props[name]["text"].strip(),
        {props[t]["term"]: props[t]["definition"] for t in sorted(set(terms))},
        {c: props[c].get("text", "").strip() for c in sorted(set(citing)) if c != name},
    )
