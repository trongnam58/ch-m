"""The open questions inside the policy graph: clause, rule, question, evidence, activity.

A question hangs on the rules it can change, so a conclusion can be traced to the clause it
comes from, to what is open about it and to the document that would settle it.
"""

from collections.abc import Mapping

from lawkg import source
from lawkg.schema import EdgeType, KGEdge, KGNode, KnowledgeGraph, NodeLabel
from v90.core.graph import catalog
from v90.logic.assumptions import activities

from .questions import Question

RULE, QUESTION, EVIDENCE = "Rule", "OpenQuestion", "Evidence"
MAY_CHANGE, SETTLED_BY = "MAY_CHANGE", "SETTLED_BY"


def _on(name: str, acts: frozenset) -> list[KGEdge]:
    return [KGEdge(name, f"Activity:{a}", EdgeType.ON) for a in sorted(acts)]


def build(book: Mapping[str, Question]) -> KnowledgeGraph:
    nodes, edges = [], []
    codes = sorted({c for q in book.values() for c in q.rules})
    for code in codes:
        nodes.append(KGNode(code, RULE, {"template": catalog()[code].template}))
        edges += [KGEdge(code, catalog()[code].clause, EdgeType.GROUNDED_IN), *_on(code, activities(code))]
    for name, q in book.items():
        nodes += [
            KGNode(
                name, QUESTION, {"ask": q.ask, "now": q.now, "otherwise": dict(q.change), "status": "open"}
            ),
            KGNode(f"{name}.evidence", EVIDENCE, {"text": q.evidence}),
        ]
        edges += [KGEdge(name, code, MAY_CHANGE) for code in q.rules]
        edges += [KGEdge(name, f"{name}.evidence", SETTLED_BY), *_on(name, q.reads)]
    acts = {e.target for e in edges if e.type == EdgeType.ON}
    nodes += [KGNode(a, NodeLabel.ACTIVITY, {"name": a.removeprefix("Activity:")}) for a in sorted(acts)]
    graph = KnowledgeGraph.from_dict(source.policy()["policy"]).merge(nodes, edges)
    if dangling := graph.validate():
        raise ValueError(f"Dangling edges: {dangling[:3]}")
    return graph


def trace(graph: KnowledgeGraph, code: str) -> dict:
    """From a rule: the clause it checks, what is open about it, and what would settle that."""
    node = graph.node_index()
    clause = graph.out_edges(code, EdgeType.GROUNDED_IN)[0].target
    open_ = [e.source for e in graph.edges_of_type(MAY_CHANGE) if e.target == code]
    return {
        "clause": clause,
        "text": node[clause].props["text"].strip(),
        "questions": {
            q: {
                "ask": node[q].props["ask"],
                "evidence": [node[e.target].props["text"] for e in graph.out_edges(q, SETTLED_BY)],
            }
            for q in open_
        },
    }
