"""Check independent monetary assertions with a single exact nanosecond clock."""

from collections.abc import Mapping

from v82 import finance as prior
from v82.workflow import FIELDS

from .semantics import _stamp


def assertion(*, as_of, **fields):
    """Validate a custodian-supplied fact using the same clock as both audits."""
    ns = _stamp(as_of)
    if ns is None:
        raise ValueError("Unsupported monetary assertion time")
    return prior.assertion(as_of=prior._time(ns), **fields)


def check(case, code, *, assertions=(), allowed_sources=None):
    """Preserve the frozen provenance policy and reject lossy clock matches."""
    if code not in FIELDS or not isinstance(allowed_sources, Mapping) or not assertions:
        return "unverified"
    if not prior._cited(case, code):
        return "unverified"
    # The frozen graph uses pandas. Check every cited timestamp against the
    # source string, including the pending and acceptance anchors for R14.
    cited = {uid for path in case.record["details"][code]["citations"] for uid in path}
    for event in case.graph.events:
        if (
            event.uid in cited
            and _stamp(event.values.get("time:timestamp")) != event.time
        ):
            return "unverified"
    facts = []
    for item in assertions:
        if isinstance(item, Mapping) and (ns := _stamp(item.get("as_of"))) is not None:
            facts.append({**item, "as_of": prior._time(ns)})
    return prior.check(case, code, assertions=facts, allowed_sources=allowed_sources)
