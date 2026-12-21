"""Paired eight-rule audit using a common, timestamp-validated input."""

from v82.matched import objects, relational

from . import semantics, sql


def evaluate(rows, backend):
    events = semantics.normalize(rows)
    if backend == "kg":
        return objects(events) | semantics.audit(events)
    if backend == "sql":
        return relational(events) | sql.audit(events)
    raise ValueError("Unknown backend")


def compare(rows):
    rows = list(rows)
    return {backend: evaluate(rows, backend) for backend in ("kg", "sql")}
