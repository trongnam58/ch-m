"""From a clause, or from a plain question, to candidates a person can accept or refuse.

find -> draft (lawkg) -> rules -> other readings, each with a case that shows it -> exceptions.
The model only ever proposes data. Nothing here changes a rule or an answer of v9.0.
"""

import json
from collections.abc import Container, Mapping, Sequence

from lawkg import extract, graph, source
from lawkg.schema import EdgeType, KGEdge, KGNode, KnowledgeGraph
from v90.core.graph import catalog

from . import assume, model, references, rules

EXCEPTION, READS_AS, CANDIDATE, VERIFIED = "EXCEPTION_TO", "READS_AS", "candidate", "verified"


def draft(client: model.Client, clauses: Sequence[str]) -> dict[str, dict]:
    return {c: extract.draft(client, c) for c in clauses}


def compiled(clauses: Mapping[str, Mapping]) -> dict[str, list[rules.Rule]]:
    """clause -> its rules. A rule that fails an example never gets here."""
    out = {}
    for clause, drafted in clauses.items():
        made = [
            r
            for name, norm in drafted["norms"].items()
            if drafted["links"] is not None or rules.refusal(norm)
            for r in rules.compile_norm(name, norm, drafted["links"] or {})
        ]
        out[clause] = [r for r in made if not rules.failures(r)]
    return out


def matches(rule: rules.Rule, clause: str) -> list[str]:
    """Controls of v9.0 that cite the same clause and put the same two events in the same order."""
    return [
        code
        for code, r in rules.catalogue().items()
        if catalog()[code].clause == clause
        and r.op == rule.op
        and set(r.trigger) <= set(rule.trigger)
        and len(rule.needed) == 1
        and set(r.needed[0]) <= set(rule.needed[0])
    ]


def documents(clauses: Mapping[str, Mapping], approved: Container[str]) -> dict[str, str]:
    """control of v9.0 -> the document that shows what its order in the log cannot. Confirmed rules only."""
    out = {}
    for clause, made in compiled(clauses).items():
        for rule in made:
            needs = clauses[clause]["links"][f"{rule.id.rsplit('.', 1)[0]}.E1"]["missing"]
            for code in matches(rule, clause) if rule.gaps and needs and rule.id in approved else ():
                out.setdefault(code, needs)
    return out


def candidates(
    clauses: Mapping[str, Mapping], proposed: Mapping[str, Sequence[assume.Variant] | None] | None = None
) -> dict[str, dict]:
    """id -> what a person decides on. `proposed`: rule -> variants the model found open in the words."""
    out = {}
    for clause, made in compiled(clauses).items():
        for i, x in enumerate(references.limits(clause), 1):
            out[f"{clause}.X{i}"] = {
                "type": "exception",
                "clause": clause,
                "source": x.source,
                "kind": x.kind,
                "quote": x.quote,
                "national": x.national,
                "question": f"Câu này có thể làm {clause} không áp dụng cho một số hợp đồng không?",
            }
        for r in made:
            out[r.id] = {
                "type": "rule",
                "clause": clause,
                "quote": clauses[clause]["norms"][r.id.rsplit(".", 1)[0]]["quote"],
                "rule": json.loads(json.dumps(r._asdict())),
                "question": "Quy tắc này có đúng với câu luật được trích không?",
            }
            known = (proposed or {}).get(r.id)
            for i, v in enumerate(assume.variants(r) if known is None else known, 1):
                out[f"{r.id}.V{i}"] = {
                    "type": "reading",
                    "clause": clause,
                    "of": r.id,
                    "axis": v.axis,
                    "choice": v.choice,
                    "quote": v.words,
                    "why": v.why,
                    "question": f"{v.text}: cách hiểu này có chấp nhận được không?",
                }
    return out


def build(
    clauses: Mapping[str, Mapping], found: Mapping[str, Mapping], signed: Mapping[str, Mapping]
) -> KnowledgeGraph:
    """The policy graph without the references to other acts, plus every candidate with its status."""
    wrong = {(e["source"], e["target"]) for e in references.wrong_edges()}
    base = graph.build(clauses)
    edges = [e for e in base.edges if e.type != "REFERS_TO" or (e.source, e.target) not in wrong]
    nodes, more = [], []
    for name, x in found.items():
        props = {
            **{k: v for k, v in x.items() if k != "type"},
            "status": VERIFIED if name in signed else CANDIDATE,
        }
        nodes.append(KGNode(name, x["type"].capitalize(), props))
        more.append(KGEdge(name, x["clause"], EdgeType.GROUNDED_IN))
        if x["type"] == "exception":
            more += [
                KGEdge(name, x["source"], "QUOTES"),
                KGEdge(name, x["clause"], EXCEPTION, {"kind": x["kind"]}),
            ]
        if x["type"] == "reading":
            more.append(KGEdge(x["of"], name, READS_AS))
    made = KnowledgeGraph(base.nodes, tuple(edges)).merge(nodes, more)
    if dangling := made.validate():
        raise ValueError(f"Dangling edges: {dangling[:3]}")
    return made


def trusted(whole: KnowledgeGraph) -> KnowledgeGraph:
    """Only the law itself and what a person confirmed."""
    kinds = {"Exception", "Rule", "Reading", "Norm", "LegalEvent", "Evidence", "Actor"}
    keep = {n.id for n in whole.nodes if n.label not in kinds or n.props.get("status") == VERIFIED}
    return KnowledgeGraph(
        tuple(n for n in whole.nodes if n.id in keep),
        tuple(e for e in whole.edges if {e.source, e.target} <= keep),
    )


def cited() -> tuple[str, ...]:
    """Every clause a control of v9.0 cites."""
    return tuple(sorted({r.clause for r in catalog().values()} | set(source.CLAUSES)))
