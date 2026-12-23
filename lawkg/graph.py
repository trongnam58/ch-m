"""The drafted norms as nodes and edges on top of the policy graph."""

from collections.abc import Mapping

from . import readings, source, verify
from .schema import EdgeType, KGEdge, KGNode, KnowledgeGraph, NodeLabel

BEARER, EARLIER, LATER, OPTION, NEEDS, MAY_LIMIT = (
    "BEARER",
    "EARLIER_EVENT",
    "LATER_EVENT",
    "COULD_BE_RECORDED_AS",
    "NEEDS_EVIDENCE",
    "MAY_LIMIT",
)
READING, EVENT, EVIDENCE, ACTOR = "Reading", "LegalEvent", "Evidence", "Actor"


def _norm(clause: source.Clause, key: str, norm: Mapping, links: Mapping, known: set[str]) -> tuple:
    fields = ("quote", "meaning", "modality", "kind", "limit", "condition")
    props = {k: norm[k] for k in fields} | {"status": "draft", "open_words": verify.open_words(norm["quote"])}
    concept = f"Concept:{norm['bearer']}"
    bearer = concept if concept in known else f"Actor:{norm['bearer']}"
    nodes = [KGNode(key, NodeLabel.NORM, props)]
    if bearer != concept:
        nodes.append(KGNode(bearer, ACTOR, {"name": norm["bearer"]}))
    edges = [KGEdge(key, clause.id, EdgeType.GROUNDED_IN), KGEdge(key, bearer, BEARER)]
    edges += [KGEdge(c, key, MAY_LIMIT) for c in clause.cited_by]
    if norm["kind"] == readings.CONTENT:
        return nodes, edges
    events = readings.event_ids(key, norm)
    for event, words in events.items():
        link = links.get(event, {"options": [], "missing": ""})
        nodes.append(KGNode(event, EVENT, {"words": words}))
        edges.append(KGEdge(key, event, LATER if event == list(events)[-1] else EARLIER))
        for i, option in enumerate(link["options"], 1):
            for a in option["activities"]:
                edges.append(KGEdge(event, f"Activity:{a}", OPTION, {"option": i, "gap": option["gap"]}))
        if link["missing"]:
            nodes.append(KGNode(f"{event}.need", EVIDENCE, {"text": link["missing"]}))
            edges.append(KGEdge(event, f"{event}.need", NEEDS))
    return nodes, edges


def build(clauses: Mapping[str, Mapping]) -> KnowledgeGraph:
    """Refused norms stay out. Every norm and reading enters as a draft."""
    active, _ = source.law_view()
    base = KnowledgeGraph.from_dict(active)
    known = set(base.node_index())
    nodes = [KGNode(f"Activity:{a}", NodeLabel.ACTIVITY, {"name": a}) for a in source.activities()]
    edges = []
    for name, drafted in clauses.items():
        clause, links = source.clause(name), drafted["links"] or {}
        for key, norm in drafted["norms"].items():
            if norm["problems"]:
                continue
            more_nodes, more_edges = _norm(clause, key, norm, links, known)
            nodes += more_nodes
            edges += more_edges
            for r in readings.of(drafted, key):
                nodes.append(KGNode(r.id, READING, {"days": r.days, "gaps": list(r.gaps), "status": "draft"}))
                edges.append(KGEdge(key, r.id, EdgeType.FORMALIZED_AS))
                edges += [KGEdge(r.id, f"Activity:{a}", EdgeType.ON) for a in r.activities]
    graph = base.merge(nodes, edges)
    if dangling := graph.validate():
        raise ValueError(f"Dangling edges: {dangling[:3]}")
    return graph
