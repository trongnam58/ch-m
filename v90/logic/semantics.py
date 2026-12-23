"""Recurring value patterns behind closed-world violations.

A pattern is an open reading that a VIOLATION depends on. It goes to a domain
expert once per pattern, never per case, and it never changes a reference label.
Detection reads only the view.
"""

from dataclasses import dataclass

from ..core.graph import ACCEPT, ACT, CREATE, LIFE, identifier
from .assumptions import NO, SEMANTICS, atom, number

CALL = "W_Call after offers"
SUBMITTED = "A_Submitted"
LIMIT = "Limit raise"


@dataclass(frozen=True)
class Pattern:
    key: str
    rule: str
    question: str


PATTERNS = (
    Pattern(
        "P-R12-ABORT",
        "R12",
        "An aborted call after offers (ate_abort, never complete): was the call not made?",
    ),
    Pattern(
        "P-R17-LR",
        "R17",
        "Limit raise with CreditScore 0 on the offer: is the required score check missing?",
    ),
    Pattern(
        "P-R20-STAFF",
        "R20",
        "Staff-created application (no A_Submitted) with RequestedAmount 0: a real zero request?",
    ),
)


def _case_value(rows, field):
    for r in rows:
        if r.get(field) is not None and str(r.get(field)) not in ("nan", "None"):
            return r[field]
    return None


def _aborted_call(rows):
    lives = {str(r.get(LIFE) or "").lower() for r in rows if r[ACT] == CALL}
    return "ate_abort" in lives and "complete" not in lives


def _limit_raise_zero_score(rows):
    if _case_value(rows, "case:ApplicationType") != LIMIT:
        return False
    return 0 in _accepted_scores(rows)


def _staff_zero_request(rows):
    amount = number(_case_value(rows, "case:RequestedAmount"))
    return amount == 0 and all(r[ACT] != SUBMITTED for r in rows)


TESTS = {
    "P-R12-ABORT": _aborted_call,
    "P-R17-LR": _limit_raise_zero_score,
    "P-R20-STAFF": _staff_zero_request,
}


def patterns(code, verdict, rows):
    """Semantic atoms an observed VIOLATION depends on."""
    if verdict != NO:
        return frozenset()
    return frozenset(
        atom(SEMANTICS, p.key) for p in PATTERNS if p.rule == code and TESTS[p.key](rows)
    )


def _accepted_scores(rows):
    accepted = {identifier(r.get("OfferID")) for r in rows if r[ACT] == ACCEPT}
    return [
        number(r.get("CreditScore"))
        for r in rows
        if r[ACT] == CREATE and identifier(r.get("EventID")) in accepted
    ]


