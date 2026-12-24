"""Does a confirmed exception take this loan out of the clause?

Most exceptions turn on facts no loan log holds, such as a mortgage, and stay open for a reader. One
kind can be tested: a limit on the total amount of credit. Only what the person sees is used, so an
offer they may not open leaves the answer open too. Each offer counts only with exactly one finished
creation, made before the offer was accepted: a second record of A never stands in for a missing B.
"""

import re
from collections.abc import Mapping, Sequence

from v90 import repair
from v90.core.graph import ACT, CREATE, LIFE, TIME
from v90.core.sql import timestamp

from . import intake

APPLIES, CLEAR, OPEN = "applies", "does not apply", "open"
AMOUNT = re.compile(
    r"total amount of credit less than EUR (?P<low>\d[\d ]*) or more than EUR (?P<high>\d[\d ]*)"
)
FIELD, SIGNED = "OfferedAmount", "O_Accepted"


def _number(text: str) -> int:
    return int(text.replace(" ", ""))


def _amount(row: Mapping) -> float | None:
    value = intake.number(row.get(FIELD))
    return value if value and value > 0 else None  # nobody lends nothing: the field was not filled in


def _sound(row: Mapping) -> bool:
    return str(row.get(LIFE)).lower() == "complete" and timestamp(row.get(TIME)) is not None


def _created(offer: str | None, made: Sequence[Mapping], signed: Sequence[Mapping]) -> Mapping | None:
    """The one creation of this offer, or None when the records do not settle which it is."""
    mine = [r for r in made if offer is not None and repair.offer(r) == offer]
    if len(mine) != 1 or not _sound(mine[0]):
        return None
    late = any(timestamp(r[TIME]) < timestamp(mine[0][TIME]) for r in signed if repair.offer(r) == offer)
    return None if late else mine[0]


def state(quote: str, rows: Sequence[Mapping]) -> str:
    """Of the offers that were accepted, or of all offers when none was."""
    limit = AMOUNT.search(quote)
    if not limit:
        return OPEN
    signed, made = ([r for r in rows if r[ACT] == a] for a in (SIGNED, CREATE))
    if not all(map(_sound, signed)):
        return OPEN
    offers = {repair.offer(r) for r in signed or made}
    kept = [_created(o, made, signed) for o in offers]
    amounts = [r and _amount(r) for r in kept]
    if not amounts or None in amounts:
        return OPEN
    out = {not _number(limit["low"]) <= a <= _number(limit["high"]) for a in amounts}
    return OPEN if len(out) > 1 else APPLIES if out == {True} else CLEAR
