"""The one list of citations as edges of the graph, with the act, the points and the effect on each.

One edge joins two units, however often one cites the other, and `uses` keeps every occurrence with its
own effect and place. A citation of another act leads to a node of that act, never to a unit of this one.
A citation without a target is kept as a node of its own, so that it cannot be overlooked.
"""

from collections.abc import Iterable

from .citations import EXTERNAL, MISSING, PENDING
from .effects import Link
from .schema import KGEdge, KGNode

REFERS, POINTS_AT, OUTSIDE, UNRESOLVED = ("REFERS_TO", "REFERS_TO_POINT", "REFERS_OUTSIDE", "UNRESOLVED")
TYPES = frozenset((REFERS, POINTS_AT, OUTSIDE, UNRESOLVED))


def _use(x: Link) -> dict:
    return {
        "effect": x.effect, "cue": x.cue, "points": list(x.points), "place": x.place, "start": x.start,
        "end": x.end, "national": x.national, "status": x.status,
    }  # fmt: skip


def graph(links: Iterable[Link], known: Iterable[str]) -> tuple[list[KGNode], list[KGEdge]]:
    """`known`: the ids of the graph that these are added to."""
    nodes: dict[str, KGNode] = {}
    uses: dict[tuple[str, str, str], list[dict]] = {}
    known = set(known)
    for x in links:
        target, kind = x.target, REFERS
        if x.status == EXTERNAL:
            target, kind = f"{x.act}:{x.target}{''.join(x.points[:1])}", OUTSIDE
            nodes[target] = KGNode(target, "OtherAct", {"act": x.act, "provision": x.target})
        elif x.status == MISSING:
            target, kind = f"?{x.target}{'+'.join(x.points)}", UNRESOLVED
            nodes[target] = KGNode(target, "Unresolved", {"wanted": x.target, "points": list(x.points)})
        uses.setdefault((x.source, target, kind), []).append(_use(x))
        for p in x.points if kind == REFERS else ():
            if x.target + p in known:
                uses.setdefault((x.source, x.target + p, POINTS_AT), []).append(_use(x))
    return list(nodes.values()), [
        KGEdge(a, b, kind, {
            "effects": sorted({u["effect"] for u in found}),
            "pending": all(u["status"] == PENDING for u in found),
            "uses": found,
        })
        for (a, b, kind), found in uses.items()
    ]  # fmt: skip
