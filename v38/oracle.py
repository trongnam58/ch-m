"""Independent specification for complete observations and surviving affirmative certificates.
No imports from the engines, rule compiler, perturbation generator or predictions.
"""

from collections import defaultdict


def evidence(rows, either=False, strict=True):
    ids = defaultdict(set)
    for e in rows:
        ids[e.eid].add((e.act, e.time, e.offer, e.life, e.terms, e.score))

    def reliable(e):
        return (
            e.eid
            and len(ids[e.eid]) == 1
            and e.time is not None
            and e.life == "complete"
        )

    if strict and (
        len(ids) != len(rows)
        or len({e.time for e in rows}) != len(rows)
        or any(not e.eid or e.time is None for e in rows)
    ):
        raise ValueError(
            "Oracle requires a complete dated trace with unique IDs and instants"
        )
    seq = sorted({r.eid: r for r in rows if reliable(r)}.values(), key=lambda r: r.time)
    creates = {
        r.eid: r for r in seq if r.act == "O_Create Offer" and r.offer in (None, r.eid)
    }
    sends = {"O_Sent (mail and online)"}
    if either:
        sends.add("O_Sent (online only)")

    def valid(r):
        if r.act == "O_Create Offer":
            return r.eid in creates
        return r.offer in creates and creates[r.offer].time < r.time

    relevant = sends | {"O_Created", "O_Create Offer", "O_Accepted", "O_Cancelled"}
    if strict and any(
        not reliable(e)
        or not valid(e)
        or (e.act == "O_Create Offer" and e.terms is None)
        for e in rows
        if e.act in relevant
    ):
        raise ValueError("Oracle cannot certify an unresolved source link")
    cert = {k: {} for k in ("R04", "R05", "R07", "R09", "R16", "R18")}

    def record(code, row, choices):
        cert[code][row.eid] = {x.eid for x in choices}

    for i, r in enumerate(seq):
        if not valid(r):
            continue
        if r.act == "O_Created":
            c = creates[r.offer]
            adjacent = (
                i > 0
                and seq[i - 1] == c
                and all(
                    x.time is not None
                    and (x.eid in (c.eid, r.eid) or not c.time <= x.time <= r.time)
                    for x in rows
                )
            )
            record("R04", r, [c] if adjacent else [])
            record(
                "R05",
                r,
                [
                    s
                    for s in seq[i + 1 :]
                    if s.act in sends and s.offer == r.offer and s.time > r.time
                ],
            )
        if r.act == "O_Create Offer":
            record(
                "R09",
                r,
                [
                    s
                    for s in seq[i + 1 :]
                    if s.act in sends and s.offer == r.eid and s.time > r.time
                ],
            )
        if r.act in ("O_Accepted", "O_Cancelled"):
            prior = [
                s
                for s in seq[:i]
                if s.act in sends
                and s.offer == r.offer
                and valid(s)
                and s.time < r.time
            ]
            if r.act == "O_Accepted":
                record("R07", r, prior)
            else:
                record(
                    "R16", r, [s for s in prior if r.time - s.time <= 2592000000000000]
                )
        if r.act in sends:
            c = creates[r.offer]
            record("R18", r, [c] if c.terms is not None and c.terms > 0 else [])
    return cert


def clean_labels(rows, either=False):
    return {
        k: (
            "INACTIVE"
            if not anchors
            else "SATISFIED"
            if all(anchors.values())
            else "VIOLATION"
        )
        for k, anchors in evidence(rows, either).items()
    }


def surviving(clean, view):
    """Each original anchor still has an independently checkable, same-object positive witness."""
    base = evidence(clean)
    now = evidence(view, strict=False)
    # Terms are required only for R18, already checked by evidence().
    originals = {(c.eid, c.act, c.offer, c.time, c.life) for c in clean}
    preserved = {
        r.eid for r in view if (r.eid, r.act, r.offer, r.time, r.life) in originals
    }
    return {
        k: bool(rows)
        and set(rows) == set(now[k])
        and all(
            i in preserved and bool(w & now[k][i] & preserved) for i, w in rows.items()
        )
        for k, rows in base.items()
    }
