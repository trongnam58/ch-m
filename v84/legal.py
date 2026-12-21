"""A bounded Article 5/7 review task over the 2008 snapshot. No legal verdict."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache

from v5.graph import catalog, sources


@dataclass(frozen=True)
class Context:
    """Provided independently of the BPIC trace. None means unverified."""

    case: str
    party: str
    article5: bool | None
    consumer_request: bool | None
    distance_inadequate: bool | None
    concluded: bool | None
    immediate_form: bool | None

    def __post_init__(self):
        if self.party not in ("creditor", "ancillary_supplier", "unknown"):
            raise ValueError("Unsupported role in the agreement")
        for flag in (
            self.article5,
            self.consumer_request,
            self.distance_inadequate,
            self.concluded,
            self.immediate_form,
        ):
            if flag is not None and type(flag) is not bool:
                raise ValueError("Expected an attested boolean or None")


def typed_edges():
    """Only verified REFERS_TO edges are executable. Reverse for conditions on Art5(1)."""
    policy = sources()[1]["policy"]
    refs = {
        (e["source"], e["target"]) for e in policy["edges"] if e["type"] == "REFERS_TO"
    }
    nodes = {n["id"] for n in policy["nodes"]}
    if not {"Art5(6)", "Art5(1)", "Art5(3)", "Art5", "Art7"} <= nodes:
        raise ValueError("Incomplete policy snapshot")
    # Article membership is explicit. The remaining edges must exist in the KG.
    edges = {("Art5(1)", "part_of", "Art5")}
    for src, dst, kind, reverse in (
        ("Art5(6)", "Art5(1)", "explains", False),
        ("Art5(3)", "Art5(1)", "delivery_condition", True),
        ("Art7", "Art5", "party_exception", True),
    ):
        if (src, dst) in refs:
            edges.add((dst, kind, src) if reverse else (src, kind, dst))
    return tuple(sorted(edges))


def prepare_sql(db, edges):
    db.execute("CREATE TABLE edge(a,kind,b)")
    db.executemany("INSERT INTO edge VALUES(?,?,?)", edges)
    db.execute("CREATE INDEX edge_a ON edge(a)")


def reach_sql(db, root):
    return {
        x
        for (x,) in db.execute(
            """WITH RECURSIVE path(n) AS (
          SELECT ? UNION SELECT b FROM edge JOIN path ON path.n=edge.a
        ) SELECT n FROM path""",
            (root,),
        )
    }


def reach(root, edges, method):
    if method == "flat":
        return {root}
    if method == "sql":
        with closing(sqlite3.connect(":memory:")) as db:
            prepare_sql(db, edges)
            return reach_sql(db, root)
    if method != "kg":
        raise ValueError("Unknown traversal")
    found = set()
    pending = [root]
    while pending:
        cur = pending.pop()
        if cur not in found:
            found.add(cur)
            pending.extend(b for a, _, b in edges if a == cur)
    return found


@lru_cache(maxsize=32)
def _closure(root, edges, method):
    return frozenset(reach(root, edges, method))


def scope(code, ctx=None, method="kg"):
    root = catalog()[code].clause

    reachable = (
        _closure(root, typed_edges(), method)
        if root in ("Art5(1)", "Art5(6)")
        else {root}
    )
    return interpret(root, ctx, reachable)


def interpret(root, ctx, reachable):
    def note(result, refs):
        return {"follow_up": result, "sources": sorted(refs)}

    if root not in ("Art5(1)", "Art5(6)"):
        return note("OUTSIDE_PILOT", {root})
    base = reachable & {root, "Art5(1)"}
    if ctx is None:
        return note("UNASSESSED", base)
    if not {"Art5(1)", "Art5(3)", "Art5", "Art7"} <= reachable:
        return note("MISSING_REFERENCE", base)
    if ctx.article5 is not True:
        return note("OUTSIDE_PILOT" if ctx.article5 is False else "NEED_SCOPE", base)
    party = base | {"Art5", "Art7"}
    if ctx.party == "unknown":
        return note("NEED_PARTY", party)
    if ctx.party == "ancillary_supplier":
        return note("EXEMPT_SUPPLIER", party)
    refs = party | {"Art5(3)"}
    triggers = (ctx.consumer_request, ctx.distance_inadequate, ctx.concluded)
    if False in triggers:
        return note("DISTANCE_CONDITION_INACTIVE", refs)
    if None in triggers:
        return note("NEED_CONDITIONS", refs)
    if ctx.immediate_form is None:
        return note("NEED_EVIDENCE", refs)
    return note("FORM_RECORDED" if ctx.immediate_form else "REVIEW_MISSING_FORM", refs)
