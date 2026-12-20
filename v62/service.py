"""P2 endpoint for a pre-authorized, one-time disclosure plan."""
from v5.graph import CASE
from v60 import RULES
from v61.policy import Review
from .proof import obligations, check_paths
from .allocation import plan


def direct(rows, grant, *, approved_pool=None):
    """Trusted upstream supplies a positive allowlist, never a second viewer.

    Pass the original grant alone to keep the exact v6.1 view. The optional
    pool must independently authorize every event for this subject and purpose.
    Choose this view before any disclosure. The service does not authorize IDs.
    """
    if (not rows or grant.level(grant.case)!="P2"
            or any(r.get(CASE)!=grant.case for r in rows)):
        return {"kind":"withheld"}
    r = Review(rows)
    proofs = obligations(r)
    selected = grant
    if approved_pool is not None:
        if not isinstance(approved_pool,frozenset):
            raise ValueError("Expected immutable server-side allowlist")
        selected = plan(r.graph,grant,approved_pool,proofs)
    packets = [r.release(c,selected) for c in RULES]
    view = r.allowed(selected)
    for packet in packets:
        if packet["kind"]=="exact" and not check_paths(packet,view,proofs.get(packet["rule"])):
            raise ValueError("Direct evidence verification failed")
    return packets
