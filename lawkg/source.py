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


def law_view() -> tuple[dict, list[dict]]:
    """The graph of the law without two references known to be wrong, and those two with the reason.

    Article 25(2) speaks of Articles 5a and 8 of Decision 1999/468/EC, not of this directive. The
    file itself stays as it is, because v9.0 reads it too.
    """
    raw = policy()["policy"]
    text = next((n["props"].get("text", "") for n in raw["nodes"] if n["id"] == "Art25(2)"), "")
    external = all(s in text for s in ("Article 5a(1) to (4)", "Decision 1999/468/EC", "Article 8 thereof"))
    if not external:
        return raw, []
    kept, excluded = [], []
    for edge in raw["edges"]:
        if (
            edge["type"] == "REFERS_TO"
            and edge["source"] == "Art25(2)"
            and edge["target"] in {"Art5", "Art8"}
        ):
            excluded.append({"edge": edge, "reason": "external_reference", "document": "1999/468/EC"})
        else:
            kept.append(edge)
    return {**raw, "edges": kept}, excluded


def clause(name: str) -> Clause:
    graph, _ = law_view()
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
