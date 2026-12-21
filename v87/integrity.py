"""Compare parts of an export to a separately authenticated snapshot.

A match establishes equality of the selected observations only. It says nothing
about independent corroboration, missing original events, or a legal outcome.
"""

from dataclasses import dataclass

from v5.graph import ACT, CASE, LIFE, TIME, key
from v55 import policy

BINARY = frozenset((policy.YES, policy.NO))
# Stress-derived comparison policy. This is an ablation, not a trust policy.
WATCH = frozenset({"R05", "R07", "R09", "R14", "R16", "R17", "R21"})
COLUMNS = ("EventID", "OfferID", ACT, LIFE, TIME)
VALUES = {
    "R13": ("case:ApplicationType",),
    "R14": ("OfferedAmount", "MonthlyCost"),
    "R17": ("CreditScore",),
    "R18": ("NumberOfTerms",),
    "R19": ("Selected",),
    "R20": (policy.AMOUNT,),
    "R21": ("MonthlyCost", "OfferedAmount"),
}
ACTIVITIES = {
    "R01": ("A_Create Application", "A_Concept"),
    "R13": ("A_Create Application", "A_Accepted"),
    "R20": (policy.APP,),
}


@dataclass(frozen=True)
class Snapshot:
    case: str
    batch: str
    valid_from: int
    valid_until: int
    issuer: str
    fields: tuple[tuple[str, str], ...]


def projections(case):
    g = case.graph
    digests = {}
    common = {}
    for code in sorted(g.rules):
        # Chain constraints need all intervening events. Call checks need W*.
        if code in ACTIVITIES:
            scope = ACTIVITIES[code]
        elif code in {"R03", "R04", "R12"}:
            scope = "all"
        else:
            scope = "process"
        columns = (*COLUMNS, *VALUES.get(code, ()))
        if (scope, columns) not in common:
            rows = [
                key(*(e.values.get(k) for k in columns))
                for e in g.events
                if (
                    scope == "all"
                    or (scope == "process" and not e.act.startswith("W_"))
                    or (isinstance(scope, tuple) and e.act in scope)
                )
            ]
            common[scope, columns] = key("v87-scope", g.case, columns, sorted(rows))
        digests[code] = common[scope, columns]
        if code == "R20":
            # Policy also compares case-level copies on non-application rows.
            amounts = {
                key(e.values[policy.AMOUNT])
                for e in g.events
                if e.values.get(policy.AMOUNT) is not None
            }
            digests[code] = key(digests[code], sorted(amounts))
    return digests


def compare(case, snapshot, *, batch, now, trusted):
    if snapshot is None:
        return {}
    if (
        type(snapshot) is not Snapshot
        or not callable(trusted)
        or type(batch) is not str
        or not batch.strip()
        or snapshot.batch != batch
        or type(snapshot.issuer) is not str
        or not snapshot.issuer.strip()
        or type(now) is not int
        or type(snapshot.valid_from) is not int
        or type(snapshot.valid_until) is not int
        or not snapshot.valid_from <= now < snapshot.valid_until
        or snapshot.case != case.graph.case
        or not all(e.values.get(CASE) == snapshot.case for e in case.graph.events)
        or type(snapshot.fields) is not tuple
        or any(
            type(pair) is not tuple
            or len(pair) != 2
            or not all(type(t) is str and t for t in pair)
            for pair in snapshot.fields
        )
        or len(dict(snapshot.fields)) != len(snapshot.fields)
        or not dict(snapshot.fields).keys() <= case.graph.rules.keys()
        or trusted(snapshot) is not True
    ):
        raise ValueError("Unauthenticated or ambiguous snapshot")
    actual = projections(case)
    return {k: actual[k] == v for k, v in snapshot.fields}
