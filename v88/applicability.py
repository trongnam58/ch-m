"""Legal applicability assumptions derived from cross-references in the 2008/48/EC graph.

Each rule cites one paragraph. Scope provisions restrict where that paragraph
applies. A partial regime (Article 2(3)-(6)) lists the articles that still apply
through REFERS_TO edges, so a rule depends on the regime not being triggered exactly
when its paragraph, or the article holding it (HAS_PARAGRAPH), is outside that list.
Article 7 refers to Articles 5 and 6, so only rules under those articles carry the
party assumption. Case attributes resolve some atoms; the rest stay open questions
for a legal expert. This is not a legal verdict.
"""

from collections import defaultdict
from dataclasses import dataclass
from functools import cache, lru_cache

import pandas as pd

from v5.graph import ACCEPT, ACT, CREATE, TIME, catalog, identifier, sources
from v52.controls import timestamp

from .assumptions import number

APPLIES, APPLIES_UNDER, NOT_APPLICABLE = "APPLIES", "APPLIES_UNDER", "NOT_APPLICABLE"
LOW, HIGH = 200.0, 75000.0  # Article 2(2)(c), EUR
CCD2_START = int(pd.Timestamp("2026-11-20", tz="UTC").value)


@dataclass(frozen=True)
class Provision:
    node: str | None  # KG node whose edges define the provision
    atom: str
    kind: str
    reading: str


PARTIAL = (
    Provision(
        "Art2(3)",
        "applies:not Art2(3)",
        "partial_regime",
        "not an overdraft repayable on demand or within three months",
    ),
    Provision("Art2(4)", "applies:not Art2(4)", "partial_regime", "not overrunning"),
    Provision(
        "Art2(5)",
        "applies:not Art2(5)",
        "partial_regime",
        "not concluded by a mutual organisation under the Member State option",
    ),
    Provision(
        "Art2(6)",
        "applies:not Art2(6)",
        "partial_regime",
        "not a rescheduling after default under the Member State option",
    ),
)
PARTY = Provision(
    "Art7",
    "applies:creditor",
    "party",
    "the bank informs as creditor, not as an ancillary credit intermediary",
)
EXCLUSIONS = (
    Provision(
        "Art2(2)",
        "applies:Art2(2)(c)",
        "exclusion",
        "total amount of credit from EUR 200 to EUR 75 000",
    ),
    Provision(
        "Art2(2)",
        "applies:Art2(2)(e)",
        "exclusion",
        "not an overdraft repayable within one month",
    ),
    Provision(
        "Art2(2)",
        "applies:Art2(2)(f)",
        "exclusion",
        "not free of interest and charges, not repayable within three months",
    ),
    Provision(
        "Art2(2)",
        "applies:Art2(2)(other)",
        "exclusion",
        "none of points (a), (b), (d), (g) to (l) of Article 2(2)",
    ),
)
CONTEXT = (
    Provision(
        None,
        "applies:instrument 2008/48",
        "context",
        "concluded before 20 November 2026, when Directive (EU) 2023/2225 applies",
    ),
    Provision(
        None,
        "applies:currency EUR",
        "context",
        "amounts are in euro; the log records no currency",
    ),
    Provision(
        None,
        "applies:national transposition",
        "context",
        "the national transposition keeps these clauses as in the Directive",
    ),
)
PROVISIONS = (*EXCLUSIONS, *PARTIAL, PARTY, *CONTEXT)


@lru_cache(maxsize=1)
def graph():
    """(node ids, REFERS_TO targets by source, article of each paragraph)."""
    policy = sources()[1]["policy"]
    refs, parent = defaultdict(set), {}
    for e in policy["edges"]:
        if e["type"] == "REFERS_TO":
            refs[e["source"]].add(e["target"])
        elif e["type"] == "HAS_PARAGRAPH":
            parent[e["target"]] = e["source"]
    nodes = frozenset(n["id"] for n in policy["nodes"])
    needed = {p.node for p in PROVISIONS if p.node} | {
        r.clause for r in catalog().values()
    }
    if not needed <= nodes:
        raise ValueError("Policy graph lacks a scope provision or a rule clause")
    return nodes, {k: frozenset(v) for k, v in refs.items()}, parent


def covered(provision, clause):
    """Does the provision's REFERS_TO list keep this paragraph in force?"""
    _, refs, parent = graph()
    targets = refs.get(provision, frozenset())
    return clause in targets or parent.get(clause) in targets


@cache
def rule_assumptions(code):
    """Legal atoms a rule depends on, decided by graph traversal."""
    _, refs, parent = graph()
    clause = catalog()[code].clause
    need = {p.atom for p in (*EXCLUSIONS, *CONTEXT)}
    need |= {p.atom for p in PARTIAL if not covered(p.node, clause)}
    if parent.get(clause) in refs.get(PARTY.node, frozenset()):
        need.add(PARTY.atom)
    return frozenset(need)


def _offer(rows):
    """The accepted offer if any, else the largest offer, as a create row."""
    creates = [r for r in rows if r[ACT] == CREATE]
    accepted = {identifier(r.get("OfferID")) for r in rows if r[ACT] == ACCEPT}
    chosen = [r for r in creates if identifier(r.get("EventID")) in accepted]
    pool = chosen or creates
    if not pool:
        return None
    return max(pool, key=lambda r: number(r.get("OfferedAmount")) or 0.0)


def resolve(rows):
    """Atoms decided by the case itself: True, False, or None when open."""
    out = {}
    offer = _offer(rows)
    amount = number(offer.get("OfferedAmount")) if offer else None
    if not amount:
        requested = [number(r.get("case:RequestedAmount")) for r in rows]
        amount = max((x for x in requested if x), default=None)
    terms = number(offer.get("NumberOfTerms")) if offer else None
    cost = number(offer.get("MonthlyCost")) if offer else None
    if amount:
        out["applies:Art2(2)(c)"] = LOW <= amount <= HIGH
    if terms and terms > 1:
        out["applies:Art2(2)(e)"] = True
    if terms and terms > 3:
        out["applies:not Art2(3)"] = True
        if cost and amount and cost * terms > amount:
            out["applies:Art2(2)(f)"] = True
    times = [t for t in (timestamp(r.get(TIME)) for r in rows) if t is not None]
    if times and max(times) < CCD2_START:
        out["applies:instrument 2008/48"] = True
    elif times and min(times) >= CCD2_START:
        out["applies:instrument 2008/48"] = False
    return out


def applicability(code, resolved):
    """(status, atoms): the false atoms when not applicable, else the open ones."""
    need = rule_assumptions(code)
    false = frozenset(a for a in need if resolved.get(a) is False)
    if false:
        return NOT_APPLICABLE, false
    open_ = frozenset(a for a in need if resolved.get(a) is not True)
    return (APPLIES_UNDER if open_ else APPLIES), open_


def table():
    """Per rule: clause, regimes that exclude it, party atom, atom count."""
    out = {}
    for code, rule in sorted(catalog().items()):
        need = rule_assumptions(code)
        out[code] = {
            "clause": rule.clause,
            "excluded_under": [p.node for p in PARTIAL if p.atom in need],
            "party": PARTY.atom in need,
            "legal_atoms": len(need),
        }
    return out
