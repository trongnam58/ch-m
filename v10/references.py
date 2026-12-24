"""Which provisions a clause leans on, and which may switch it off.

lawkg reads every citation once, with its points, its act and what it does (citations.py, effects.py).
`links` is that one list. The search, the exported graph and the form all read it. "Only Articles 1 to 3
and 6 shall apply" is an exception to every article it leaves out, to which no link can lead: `limits`
reads those from the words. Everything found is a candidate for a person to confirm. The file of the law
is never changed, because v9.0 reads it too.
"""

import re
from collections.abc import Callable, Iterable
from typing import NamedTuple

from lawkg import citations as reader
from lawkg import effects, source
from lawkg.citations import Citation, article
from lawkg.document import flat
from lawkg.effects import Link

LEFT_OUT, IN_PART, DISAPPLIED, OWN, WHOLE, OVERRIDES, UNREAD = (
    "không có tên trong danh sách được áp dụng",
    "chỉ một phần có tên trong danh sách được áp dụng",
    "bị nói rõ là không áp dụng",
    "điều kiện loại trừ của chính khoản này",
    "loại trừ cho cả chỉ thị",
    "vẫn áp dụng dù có khoản này",
    "có dẫn tới khoản này, chưa rõ có phải ngoại lệ không",
)
THIS = re.compile(
    r"\bThis (?:provision|paragraph|obligation|(?P<all>Article)) shall not apply\b"
    r"|\bnot (?:to )?apply this (?:paragraph|(?P<every>Article))\b"
)
WHOLE_ACT = re.compile(
    r"\bThis (?:Directive|Regulation) shall not apply\b"
    r"|\bexempt from the application of this (?:Directive|Regulation)\b"
)


class Limit(NamedTuple):
    source: str
    clause: str
    kind: str
    quote: str
    national: bool  # only if a Member State has chosen it
    status: str = "candidate"
    points: tuple[str, ...] = ()  # of the clause, that still apply


def texts() -> dict[str, str]:
    return source.texts()


def children(unit: str) -> list[str]:
    return [u for u in texts() if u.startswith(unit + "(")]


def node(target: str) -> str | None:
    """The unit with this name. None when the edition that is open does not have it."""
    return target if target in texts() else None


def citations(home: str, text: str) -> list[Citation]:
    """Every provision named in `text`, which is the text of unit `home`."""
    return reader.citations(home, text, source.provisions())


@source.per_law
def links() -> tuple[Link, ...]:
    return effects.links(texts(), source.provisions())


@source.per_law
def _by_unit() -> dict[str, list[Link]]:
    out: dict[str, list[Link]] = {}
    for x in links():
        out.setdefault(x.source, []).append(x)
    return out


def of(unit: str) -> list[Link]:
    return _by_unit().get(unit, [])


def all_citations() -> tuple[Citation, ...]:
    return tuple(c for unit, text in texts().items() for c in citations(unit, text))


def pairs() -> set[tuple[str, str]]:
    """(source, target) of every citation that stays inside the act."""
    return {(x.source, x.target) for x in links() if x.inside}


def unresolved() -> list[Link]:
    """Citations with no target in this edition, and those only a person can settle."""
    return [x for x in links() if x.status in (reader.MISSING, reader.PENDING)]


def wrong_edges() -> list[dict]:
    """References of the old graph whose words name another act, and never this one."""
    if source.imported():
        return []
    # The graph read "Article 5a(1)" of the other act as Article 5.
    outside = {
        (x.source, unit): x.act
        for x in links()
        if x.act
        for unit in (x.target, article(x.target), re.sub(r"[a-z]$", "", article(x.target)))
    }
    return [
        {**e, "act": outside[key]}
        for e in source.policy()["policy"]["edges"]
        if e["type"] == "REFERS_TO" and (key := (e["source"], e["target"])) in outside.keys() - pairs()
    ]


def _sentences(unit: str) -> list[tuple[int, int, str]]:
    text = flat(texts()[unit])
    return [(a, b, text[a:b]) for a, b in effects.sentences(text)]


def _only(unit: str, named: list[Link], sentence: str, a: int, clause: str) -> tuple[str, tuple] | None:
    """What a sentence "only Articles ... shall apply" says of a clause it does or does not name."""
    here = "Article" not in sentence[named[0].start - a : named[0].end - a]
    if here and article(unit) != article(clause):
        return None  # "only paragraph 1 shall apply" speaks of its own article
    hits = [x for x in named if effects.covers(x, clause)]
    if not hits:
        return (IN_PART if any(article(x.target) == clause for x in named) else LEFT_OUT), ()
    if all(x.points or x.place for x in hits):
        return IN_PART, tuple(p for x in hits for p in x.points)
    return None


def _said(unit: str, a: int, sentence: str, clause: str) -> tuple[str, tuple] | None:
    """(kind, points that still apply) of one sentence for one clause."""
    held = [x for x in of(unit) if x.sentence[0] == a and x.inside]
    named = [x for x in held if x.effect == effects.ONLY_THESE]
    if named and (found := _only(unit, named, sentence, a, clause)):
        return found
    if WHOLE_ACT.search(sentence):
        return WHOLE, ()
    if m := THIS.search(sentence):
        whole = (m["all"] or m["every"]) and article(unit) == article(clause)
        return (OWN, ()) if whole or unit == clause else None
    does = {x.effect for x in held if effects.covers(x, clause)}
    if effects.DISAPPLIES in does:
        return DISAPPLIED, ()
    return (OVERRIDES, ()) if effects.OVERRIDES in does else None


def limits(clause: str) -> list[Limit]:
    """Sentences anywhere in the act that may take `clause` out of force for some agreements."""
    return [
        Limit(unit, clause, said[0], sentence, bool(effects.NATIONAL.search(sentence)), points=said[1])
        for unit in texts()
        if not unit.startswith("Annex")
        for a, _, sentence in _sentences(unit)
        if (said := _said(unit, a, sentence, clause))
    ]


def restored(unit: str, point: str) -> list[tuple[str, str]]:
    """(source, sentence) that apply the act again in spite of this exclusion."""
    return [
        (x.source, flat(texts()[x.source])[slice(*x.sentence)])
        for x in links()
        if x.effect == effects.RESTORES and x.target == unit and (not x.points or point in x.points)
    ]


def points(quote: str) -> list[tuple[str, str]]:
    """[("(a)", words), ...] of a sentence that lists cases, or [("", quote)]. Each case is a matter of
    its own: a loan may be too large without being secured by a mortgage."""
    head, colon, rest = quote.partition(":")
    marks, at = [], 0
    for letter in "abcdefghijklmnopqrstuvwxyz":
        found = re.compile(rf"(?:^|; |\s)\({letter}\) ").search(rest, at)
        if not colon or not found:
            break
        marks.append((f"({letter})", found.start(), found.end()))
        at = found.end()
    if len(marks) < 2:
        return [("", quote)]
    ends = [m[1] for m in marks[1:]] + [len(rest)]
    return [
        (name, f"{head}: {name} {rest[a:b].strip(' ;')}") for (name, _, a), b in zip(marks, ends, strict=True)
    ]


def unread(clause: str) -> list[str]:
    """Units that cite the clause and hold none of the wordings above. Article 5(3) is one: it
    replaces Article 5(1) for contracts at a distance and never says so. A reader has to look."""
    known = {x.source for x in limits(clause)} | {clause}
    citing = {
        x.source for x in links() if effects.covers(x, clause) and x.effect != effects.ONLY_THESE
    } - known
    return [u for u in texts() if u in citing and not u.startswith("Annex")]


def closure(start: str, following: Callable[[str], Iterable[str]]) -> list[str]:
    """Everything reachable, nearest first. A cycle ends where it meets a unit already seen."""
    seen, queue = [start], [start]
    while queue:
        for unit in following(queue.pop(0)):
            if unit not in seen:
                seen.append(unit)
                queue.append(unit)
    return seen[1:]


def _cited(unit: str) -> list[str]:
    """What the unit leans on. A list of what still applies, or does not, is no ground of the unit."""
    out = []
    for x in of(unit):
        if x.inside and x.effect not in effects.UNUSED:
            out += [x.target] if texts()[x.target].strip() else children(x.target)
    return list(dict.fromkeys(out))


def needs(clause: str) -> list[str]:
    """Every provision the clause relies on through its citations, directly or not."""
    return closure(clause, _cited)
