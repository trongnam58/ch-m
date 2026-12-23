"""Verdict-specific assumptions of the closed-world SQL control.

The control (v90.core.sql.statement, scoped) reads the visible log as complete and
correct. For one rule and one verdict this module names the atomic facts about the
unseen or mis-recorded part of the log under which that verdict equals the verdict
on the true log. Atoms are strings "kind:subject":

complete:X   no X event is missing or lost its complete lifecycle
complete:offer  no offer is missing together with all of its events
timed:X      X timestamps are present and correct
unique:X     no conflicting duplicate of an X event
linked:X     offer links (OfferID) of X events are correct
valued:F     recorded values of field F are correct ("X.f" or "case:f")
semantics:P  an interpretation of a recurring value pattern (semantics.py)

The subject "*" means every activity; chain templates read all intervening events.
No log data and no labels enter here, except which activities a view contains
(needed for Not Co-Existence).
"""

import math
from functools import cache

from ..core.graph import ACCEPT, CANCEL, CREATE, REFUSE, catalog

YES, NO, OFF, UNK = "SATISFIED", "VIOLATION", "INACTIVE", "UNKNOWN"
VERDICTS = (YES, NO, OFF)
BINARY = frozenset((YES, NO))
ALL = "*"
COMPLETE, TIMED, UNIQUE, LINKED, VALUED, SEMANTICS = (
    "complete",
    "timed",
    "unique",
    "linked",
    "valued",
    "semantics",
)
OBSERVATION = frozenset((TIMED, UNIQUE, LINKED, VALUED))

# Scoping exactly as statement(k, r, scoped=True).
OFFER_SCOPED = frozenset(("R04", "R05", "R07", "R09", "R16", "R18"))
ACCEPT_SCOPED = frozenset(("R06", "R14", "R17", "R19"))
OPEN_OFFERS = frozenset(("R11", "R22"))
# Rules that quantify over every offer. "complete:offer" says no offer is missing
# with all of its events, which no single-event check can see.
OFFER = "offer"
OFFER_UNIVERSAL = OFFER_SCOPED | OPEN_OFFERS | frozenset(("R21",))
TERMINALS = (ACCEPT, CANCEL, REFUSE)
GUARDS = {
    "R14": "OfferedAmount",
    "R17": "CreditScore",
    "R18": "NumberOfTerms",
    "R19": "Selected",
}
ACTIVATION_FIELD = {"R13": "case:ApplicationType"}
EXISTENCE_FIELD = {"R20": "case:RequestedAmount", "R21": "MonthlyCost"}


def number(value):
    """A finite or infinite float, or None for missing, malformed and NaN values."""
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def atom(kind_, subject_):
    return f"{kind_}:{subject_}"


def kind(a):
    return a.split(":", 1)[0]


def subject(a):
    return a.split(":", 1)[1]


def roles(rule):
    """(activation, target) as statement() binds x and y."""
    if rule.template.endswith("Precedence"):
        return rule.b, rule.a
    return rule.a, rule.b


def activities(code):
    """Activities a rule reads, including the offer events used for scoping."""
    rule = catalog()[code]
    acts = {rule.a, rule.b} - {None}
    if code in ACCEPT_SCOPED:
        acts |= {ACCEPT, CREATE}
    if code in OPEN_OFFERS:
        acts |= {CREATE, *TERMINALS}
    if code in OFFER_SCOPED:
        acts.add(CREATE)
    return frozenset(acts)


def _observed(code, acts):
    scoped = code in OFFER_SCOPED | ACCEPT_SCOPED | OPEN_OFFERS
    out = set()
    for act in acts:
        out |= {atom(TIMED, act), atom(UNIQUE, act)}
        if scoped and act.startswith("O_") and act != CREATE:
            out.add(atom(LINKED, act))
    return out


def _scope(code, verdict):
    if code in ACCEPT_SCOPED:
        # The unique accepted offer selects the target offer.
        return {atom(LINKED, ACCEPT), atom(UNIQUE, ACCEPT), atom(TIMED, ACCEPT)}
    if code in OPEN_OFFERS:
        need = {atom(LINKED, t) for t in TERMINALS}
        need |= {atom(TIMED, t) for t in TERMINALS} | {atom(TIMED, CREATE)}
        if verdict == NO:
            # A lost terminal event reopens an offer and creates an obligation.
            need |= {atom(COMPLETE, t) for t in TERMINALS}
        else:
            # A lost offer hides an obligation.
            need.add(atom(COMPLETE, CREATE))
        return need
    return set()


def _existence(code, rule, verdict):
    act, field = rule.a, EXISTENCE_FIELD[code]
    name = field if field.startswith("case:") else f"{act}.{field}"
    if verdict == OFF:
        return {atom(COMPLETE, act)}
    need = {atom(UNIQUE, act), atom(VALUED, name)}
    if code == "R20":
        # SATISFIED needs one positive request; VIOLATION reads absence as zero.
        return need | ({atom(COMPLETE, act)} if verdict == NO else set())
    # R21: every offer must carry a positive cost.
    return need | ({atom(COMPLETE, act)} if verdict == YES else set())


def _coexistence(rule, verdict, present):
    pair = (rule.a, rule.b)
    if verdict == OFF:
        return {atom(COMPLETE, a) for a in pair}
    if verdict == NO:
        return {atom(UNIQUE, a) for a in pair}
    absent = [a for a in pair if a not in present] or list(pair)
    return {atom(UNIQUE, a) for a in pair if a in present} | {
        atom(COMPLETE, a) for a in absent
    }


def _whole_offers(code, verdict):
    """Losing an entire offer hides its obligations; only a closed world rules it out."""
    if verdict in (YES, OFF) and code in OFFER_UNIVERSAL:
        return {atom(COMPLETE, OFFER)}
    if verdict == NO and code == "R08":
        return {atom(COMPLETE, OFFER)}
    return set()


@cache
def _required(code, verdict, present):
    if verdict not in VERDICTS:
        return frozenset()
    return frozenset(_base(code, verdict, present) | _whole_offers(code, verdict))


def _base(code, verdict, present):
    rule = catalog()[code]
    if code in EXISTENCE_FIELD:
        return frozenset(_existence(code, rule, verdict))
    if code == "R10":
        return frozenset(_coexistence(rule, verdict, present))
    x, y = roles(rule)
    need = _scope(code, verdict)
    if code in ACTIVATION_FIELD:
        need.add(atom(VALUED, ACTIVATION_FIELD[code]))
    if verdict == OFF:
        return frozenset(need | {atom(COMPLETE, x)})
    need |= _observed(code, (x, y))
    if code in GUARDS:
        need.add(atom(VALUED, f"{y}.{GUARDS[code]}"))
    if rule.template.startswith("Not "):
        # A forbidden pair in view is certain under deletion. Its absence is not.
        if verdict == YES:
            need |= {atom(COMPLETE, x), atom(COMPLETE, y)}
        return frozenset(need)
    chain = rule.template.startswith("Chain")
    if verdict == NO:
        need.add(atom(COMPLETE, y))
        if chain:
            need |= {atom(TIMED, ALL), atom(UNIQUE, ALL)}
    else:
        need.add(atom(COMPLETE, x))
        if chain:
            need |= {atom(COMPLETE, ALL), atom(TIMED, ALL)}
    return frozenset(need)


def required(code, verdict, present=frozenset()):
    """Atoms under which the closed-world verdict holds on the true log."""
    return _required(code, verdict, frozenset(present) if code == "R10" else frozenset())


def observational(atoms):
    """Drop closed-world atoms. What a verdict from positive evidence still needs."""
    return frozenset(a for a in atoms if kind(a) in OBSERVATION)
