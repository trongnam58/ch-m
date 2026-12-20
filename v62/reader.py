"""Deterministic reader for an explicit query plan, restricted to supplied rows.

This is an upper-bound control for structured inputs, reported separately from
Cerebras. It never fetches additional documents or receives an answer key.
"""
from .questions import step


def answer(question):
    rows = {}
    for index,raw in question["rows"].items():
        source,*fields = raw.split()
        row = {}
        for token in fields:
            alias,values = token.split("=")
            row[alias] = values.split(",")
        rows[source] = index,row
    support = set()
    results = []
    for walk in question["walk"].split(" & "):
        start,*path = walk.split("->")
        frontier = {start.split("=")[1]}
        for op in path:
            following = set()
            for source in frontier:
                if source not in rows:
                    return {"answer":"UNKNOWN","cite":""}
                index,row = rows[source]
                support.add(index)
                following.update(step(row,op))
            frontier = following
        results.append(frontier)
    hits = set.intersection(*results).intersection(question["options"])
    if len(hits)>1:
        return {"answer":"UNKNOWN","cite":""}
    pick = "ABC"[question["options"].index(next(iter(hits)))] if hits else "NONE"
    return {"answer":pick,"cite":"".join(sorted(support))}
