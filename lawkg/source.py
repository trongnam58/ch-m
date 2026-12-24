"""The law that is open: its units, definitions and citing clauses.

Without more, that is the policy file made for v9.0, with the six clauses of the pilot. `using` opens an
imported law instead (document.py), and nothing is then read from that file but the names of the bank's
activities, which are data of the business and not of the law.
"""

import json
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, wraps
from pathlib import Path
from typing import NamedTuple

from .citations import Shape, shape
from .document import HOLDERS

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "data" / "processed" / "loan_policy_2008_48.json"
CLAUSES = ("Art5(1)", "Art6(1)", "Art8(1)", "Art8(2)", "Art11(1)", "Art14(1)")
OLD_ACT = "32008L0048"  # the act the policy file and the controls of v9.0 are about
PERSON = re.compile(r"^(?:an?|any) (?:natural|legal|person|undertaking|public)\b")


class Clause(NamedTuple):
    id: str
    text: str
    definitions: dict[str, str]
    cited_by: dict[str, str]  # clauses that refer to this one and may limit or replace it


class Law(NamedTuple):
    """An imported edition, and the folder its drafts, forms and answers live in."""

    graph: Mapping  # {document, nodes, edges, unresolved}
    folder: Path

    @property
    def key(self) -> str:
        return f"{self.graph['document']['uid']} {self.graph['document']['sha256']}"


_open: ContextVar[Law | None] = ContextVar("open law", default=None)


def imported() -> Law | None:
    return _open.get()


@contextmanager
def using(law: Law) -> Iterator[Law]:
    token = _open.set(law)
    try:
        yield law
    finally:
        _open.reset(token)


def per_law(f: Callable) -> Callable:
    """`cache`, with one store for each law."""
    held = cache(lambda law, *args: f(*args))

    @wraps(f)
    def call(*args):
        law = imported()
        return held(law.key if law else "", *args)

    return call


@cache
def _old() -> dict:
    return json.loads(POLICY.read_text(encoding="utf-8"))


def policy() -> dict:
    law = imported()
    return {"policy": law.graph} if law else _old()


@per_law
def texts() -> dict[str, str]:
    """Articles, paragraphs and annexes with their own words. "" for a parent of paragraphs."""
    nodes = policy()["policy"]["nodes"]
    return {n["id"]: n["props"].get("text", "") for n in nodes if n["label"] in HOLDERS}


def own_numbers(celex: str) -> frozenset[str]:
    """32008L0048 is cited as 2008/48, and an old regulation the other way round, as 1093/2010."""
    m = re.match(r"\d(\d{4})[A-Z]+(\d{4})", celex)
    return frozenset((f"{m[1]}/{int(m[2])}", f"{int(m[2])}/{m[1]}")) if m else frozenset()


def act() -> str:
    law = imported()
    return law.graph["document"]["celex"].split("-")[0] if law else OLD_ACT


@per_law
def provisions() -> Shape:
    return shape(policy()["policy"]["nodes"], own_numbers(act()))


def edition() -> str:
    law = imported()
    return law.graph["document"]["uid"] if law else ""


def title() -> str:
    """The act as a prompt or a reader may hear it."""
    m = re.match(r"\d(\d{4})([A-Z])(\d{4})", act())
    if act()[1:] == OLD_ACT[1:]:
        return "Directive 2008/48/EC"
    kind = {"L": "Directive", "R": "Regulation", "D": "Decision"}.get(m[2], "Act") if m else "Act"
    return f"{kind} (EU) {m[1]}/{int(m[3])}" if m else act()


def of_old_law(clause: str) -> bool:
    """Is this the clause the controls of v9.0 were written for, word for word?"""
    if imported() is None:
        return True
    if act()[1:] != OLD_ACT[1:]:
        return False
    old = next((n for n in _old()["policy"]["nodes"] if n["id"] == clause), None)
    return old is not None and _words(old["props"].get("text", "")) == _words(texts().get(clause, ""))


def _words(text: str) -> str:
    """Without the marks of footnotes, which one format keeps and another drops."""
    return re.sub(r"\(\d\)(?=[\s.,;]|$)|\s", "", text)


def cite(clause: str) -> str:
    """A name for the clause that no other act or wording shares."""
    return clause if of_old_law(clause) else f"{act()} {clause}"


@per_law
def parties() -> tuple[str, ...]:
    """Who this act can oblige: the persons it defines, and the public side."""
    nodes = policy()["policy"]["nodes"]
    defined = [n["props"] for n in nodes if n["label"] == "LegalConcept"]
    people = [p["term"] for p in defined if PERSON.match(p.get("definition", ""))]
    return tuple(dict.fromkeys([*people, "Member State", "competent authority", "Commission", "unstated"]))


def activities() -> tuple[str, ...]:
    """Of the bank's log, whichever law is open."""
    return tuple(_old()["activities"])


def law_view() -> tuple[dict, list[dict]]:
    """The graph of the law without two references known to be wrong, and those two with the reason.

    Article 25(2) speaks of Articles 5a and 8 of Decision 1999/468/EC, not of this directive. The
    file itself stays as it is, because v9.0 reads it too.
    """
    raw = policy()["policy"]
    if imported():
        return raw, []  # its edges were resolved when it was read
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
