"""What the model gets to read of a long provision, and where a quote stands.

A provision is cut where the law cuts it: the opening words, then each point. The opening words are always
sent, and the points that share most words with the question follow until the budget is used. A quote
counts only when it stands inside one passage that was sent. Words of the same provision that were not
sent do not count, even if they are in the law.
"""

import re
from collections.abc import Sequence
from typing import NamedTuple

from lawkg import source
from lawkg.document import flat

BUDGET = 2500  # characters of one provision
PIECE = 900  # a longer point is cut at the end of a sentence
GAP = " […] "


class Passage(NamedTuple):
    id: str  # "Art5(1)@812-1024", characters of the text of the unit
    point: str  # "(k)", or "" for words outside a list
    start: int
    end: int


class Shown(NamedTuple):
    text: str  # as sent, with GAP where words are left out
    spans: tuple[tuple[int, int], ...]
    left_out: tuple[str, ...]  # passages that were not sent


@source.per_law
def _starts() -> dict[str, dict[str, int]]:
    """unit -> point -> where it starts. Only where the text is kept as it was read."""
    return {
        n["id"]: {f"({k.strip('()')})": at for k, at in n["props"].get("point_offsets", {}).items()}
        for n in source.policy()["policy"]["nodes"]
        if n["id"] in source.texts()
        and flat(n["props"].get("text", "")) == n["props"].get("text", "").strip()
    }


def _pieces(text: str, a: int, b: int) -> list[tuple[int, int]]:
    """Cuts a long stretch at sentence ends, or at a space when a sentence is longer than that."""
    out = []
    while b - a > PIECE:
        ends = [m.end() for m in re.finditer(r"[.;]\s+", text[a : a + PIECE])]
        cut = a + (ends[-1] if ends else max(text.rfind(" ", a, a + PIECE) - a + 1, 1))
        out.append((a, cut))
        a = cut
    return [*out, (a, b)]


@source.per_law
def cuts(unit: str) -> tuple[Passage, ...]:
    text = flat(source.texts()[unit])
    marks = sorted((at, p) for p, at in _starts().get(unit, {}).items())
    bounds = [(0, ""), *marks]
    ends = [at for at, _ in marks] + [len(text)]
    return tuple(
        Passage(f"{unit}@{a}-{b}", p, a, b)
        for (start, p), end in zip(bounds, ends, strict=True)
        for a, b in _pieces(text, start, end)
        if text[a:b].strip()
    )


def shown(unit: str, words: Sequence[str], budget: int = BUDGET) -> Shown:
    """The opening words and the passages that share most words with the question, in the order of the law."""
    from .find import tokens

    text, asked = flat(source.texts()[unit]), set(words)
    if len(text) <= budget:
        return Shown(text, ((0, len(text)),), ())
    first, *rest = cuts(unit)
    order = sorted(rest, key=lambda p: (-len(asked & set(tokens(text[p.start : p.end]))), p.start))
    taken, used = [first], first.end - first.start
    for p in order:
        if used + p.end - p.start + len(GAP) <= budget:
            taken.append(p)
            used += p.end - p.start + len(GAP)
    spans: list[tuple[int, int]] = []
    for p in sorted(taken, key=lambda p: p.start):
        if spans and spans[-1][1] == p.start:
            spans[-1] = (spans[-1][0], p.end)
        else:
            spans.append((p.start, p.end))
    left = tuple(p.id for p in cuts(unit) if p not in taken)
    return Shown(GAP.join(text[a:b].strip() for a, b in spans), tuple(spans), left)


def holds(unit: str, sent: Shown, quote: str) -> bool:
    """Does the quote stand inside one passage the model was sent?"""
    return place(unit, sent, quote) is not None


def place(unit: str, sent: Shown, quote: str) -> Passage | None:
    """Where the quote stands, with the point it opens in."""
    text, quote = flat(source.texts()[unit]), flat(quote)
    for a, b in sent.spans if quote else ():
        at = text.find(quote, a, b)
        if at >= 0:
            end = at + len(quote)
            point = next((p.point for p in reversed(cuts(unit)) if p.start <= at), "")
            return Passage(f"{unit}@{at}-{end}", point, at, end)
    return None


def whole(unit: str) -> Shown:
    text = flat(source.texts()[unit])
    return Shown(text, ((0, len(text)),), ())
