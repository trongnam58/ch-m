"""Immutable nodes and edges of the law graph, and the labels this pilot adds to it."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


class NodeLabel:
    NORM = "Norm"
    ACTIVITY = "Activity"


class EdgeType:
    GROUNDED_IN = "GROUNDED_IN"  # Norm -> the clause it comes from
    FORMALIZED_AS = "FORMALIZED_AS"  # Norm -> each possible reading
    ON = "ON"  # reading -> activity


@dataclass(frozen=True)
class KGNode:
    id: str
    label: str
    props: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "props": dict(self.props)}


@dataclass(frozen=True)
class KGEdge:
    source: str
    target: str
    type: str
    props: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.source, self.target, self.type)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "type": self.type,
            "props": dict(self.props),
        }


@dataclass(frozen=True)
class KnowledgeGraph:
    """Đồ thị bất biến. Dùng `merge` để tạo đồ thị mới thay vì sửa tại chỗ."""

    nodes: tuple[KGNode, ...] = ()
    edges: tuple[KGEdge, ...] = ()

    def node_index(self) -> dict[str, KGNode]:
        return {n.id: n for n in self.nodes}

    def nodes_with_label(self, label: str) -> list[KGNode]:
        return [n for n in self.nodes if n.label == label]

    def edges_of_type(self, edge_type: str) -> list[KGEdge]:
        return [e for e in self.edges if e.type == edge_type]

    def out_edges(self, node_id: str, edge_type: str = "") -> list[KGEdge]:
        return [
            e
            for e in self.edges
            if e.source == node_id and (not edge_type or e.type == edge_type)
        ]

    def merge(self, nodes: Iterable[KGNode], edges: Iterable[KGEdge]) -> "KnowledgeGraph":
        """Trả về đồ thị mới; node/cạnh trùng khoá thì bản mới ghi đè bản cũ."""
        node_map = {n.id: n for n in self.nodes}
        node_map.update({n.id: n for n in nodes})
        edge_map = {e.key: e for e in self.edges}
        edge_map.update({e.key: e for e in edges})
        return KnowledgeGraph(nodes=tuple(node_map.values()), edges=tuple(edge_map.values()))

    def validate(self) -> list[str]:
        """Liệt kê cạnh trỏ tới node không tồn tại (rỗng nghĩa là hợp lệ)."""
        ids = {n.id for n in self.nodes}
        return [
            f"{e.type}: {e.source} -> {e.target}"
            for e in self.edges
            if e.source not in ids or e.target not in ids
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "KnowledgeGraph":
        return KnowledgeGraph(
            nodes=tuple(KGNode(n["id"], n["label"], dict(n.get("props", {}))) for n in data["nodes"]),
            edges=tuple(
                KGEdge(e["source"], e["target"], e["type"], dict(e.get("props", {})))
                for e in data["edges"]
            ),
        )
