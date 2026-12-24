"""What one citation does to the provision it names, read from the words beside it.

The idea of cue words within a short window, the longest match first, is that of Sannier et al. (REFSQ
2016). The English cues and the classes are written for this project. They were written after reading
Directive 2008/48/EC and before opening another act, so another act is a test of them (lawbench.py).

One list of links serves the search, the exported graph and the form. Each citation keeps its own effect:
two sentences of one paragraph may use the same provision in different ways. A citation no cue explains
is a plain `cites`. It is never guessed to be an exception.
"""

import re
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from .citations import PENDING, RESOLVED, SENTENCE, Citation, Shape, article, citations
from .document import flat

(CITES, RELIES, DEFINES, CONDITION, ONLY_THESE, DISAPPLIES, OVERRIDES, RESTORES, EXCEPT, BESIDE, AMENDS) = (
    "cites",  # no cue
    "relies on",  # in accordance with, set out in, under
    "definition",  # as defined in, within the meaning of
    "condition",  # agreements referred to in, where paragraph 2 applies
    "applies only",  # only Articles ... shall apply
    "disapplies",  # Articles 5 and 6 shall not apply
    "overrides",  # notwithstanding, by way of derogation from
    "restores",  # overrides an exclusion, so the act applies again
    "except",  # except in the cases referred to in
    "without prejudice",  # both apply
    "amends",
)
UNUSED = frozenset((ONLY_THESE, DISAPPLIES, AMENDS))  # the source does not lean on what it names

# Up to a few words may stand between the cue and the citation: "the exclusion provided for in".
GAP = (
    r"(?:\s+(?:the|any|a|an|that|those|cases?|point|provided)\b"
    r"(?:(?!\b(?:Articles?|paragraphs?|Annex(?:es)?)\s+(?:\d|[IVXL]+\b))[^,;:.()]){0,70})?\s*$"
)
LEAN = (
    r"\b(?:in accordance with|pursuant to|under|by virtue of|laid down (?:in|by)|set out in|"
    r"provided for (?:in|by|under)|provided (?:in|under)|referred to in|required (?:by|under|in)|"
    r"specified in|listed in|mentioned in|indicated in|stipulated in|comply(?:ing)? with|compliance with|"
    r"complies with|meets?|fulfil(?:s|led)?|based on|on the basis of|established (?:in|by|under))\s*(?:the\s*)?$"
)
CUES = (
    (
        BESIDE,
        re.compile(rf"\b(?:without prejudice|in addition) to{GAP}", re.IGNORECASE),
    ),
    (
        OVERRIDES,
        re.compile(
            rf"\b(?:notwithstanding|(?:by way of |by |in )?derogat(?:ion|ing|es?) from|despite){GAP}",
            re.IGNORECASE,
        ),
    ),
    (
        DISAPPLIES,
        re.compile(
            rf"\b(?:not to apply|not apply|not be (?:required|obliged) to apply|(?:exempt|exempted|exemption) from)"
            rf"(?:{GAP}|(?!\s+this\b)\s[^,;:.()]{{0,90}}\b(?:referred to|laid down|set out|provided for) in\s*$)",
            re.IGNORECASE,
        ),
    ),
    # The negation must govern the right itself, not information about it.
    (
        DISAPPLIES,
        re.compile(
            r"\b(?:shall not provide for|(?:is|are) not entitled to|shall not be entitled to)"
            r"\s+(?:the |a )?(?:right(?: of [a-z-]+)?|compensation|reimbursement|refund)"
            r"\s+(?:set out|laid down|referred to|provided for) in\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        EXCEPT,
        re.compile(
            rf"\b(?:except(?: for| in| where| as)?|with the exception of|other than|save){GAP}",
            re.IGNORECASE,
        ),
    ),
    (
        DEFINES,
        re.compile(
            r"\b(?:defined in|within the meaning of|definitions? (?:laid down |set out |provided for )?in|"
            r"meaning (?:given|assigned|laid down)[^,;:.]{0,20}(?:in|by))\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        CONDITION,
        re.compile(
            r"\b(?:(?:agreements?|contracts?|credits?|facilit(?:y|ies)|cases?|services|persons|creditors)\b"
            r"(?:(?!\b(?:that|information|shall|contain)\b)[^,;:.()]){0,70}\b(?:referred to in|covered by|falling under|defined under)"
            r"|fall(?:s|ing)? (?:within|under|outside) (?:the )?scope of|insofar as)\s*$",
            re.IGNORECASE,
        ),
    ),
    (RELIES, re.compile(LEAN, re.IGNORECASE)),
)
WHERE = re.compile(r"\b(?:where|if|when|insofar as)\s*$", re.IGNORECASE)
APPLIED = re.compile(r"^\s*,?\s*(?:applies|apply|is applicable|are applicable)\b")
STOPPED = re.compile(
    r"^(?:[^,;:.]{0,90}?)\b(?:shall|do|does|may|need|should) not (?:\w+ )?(?:apply|be applied)\b"
)
CHANGED = re.compile(
    r"^[^.;]{0,40}\b(?:is|are|shall be) (?:hereby )?(?:amended|replaced|repealed|inserted|deleted|added)\b"
    r"|^,?\s*the following (?:\w+ ){1,3}(?:is|are|shall be) (?:added|inserted)\b"
)
ONLY = re.compile(r"\b[Oo]nly\s+(?:the provisions of\s+)?(?=(?:Article|point|paragraph)s?\b)")
ONLY_LISTED = re.compile(
    r"\b[Oo]nly\s+the\s+following\s+(?:Articles|paragraphs|provisions|points)\b[^:.;]{0,60}\bappl(?:y|ies)\b[^:.;]{0,60}:"
)
# "Member States may decide not to apply: (a) Articles 11 and 14 to ...; (b) Article 15 to ..."
NONE_LISTED = re.compile(r"\bnot\s+(?:to\s+)?apply:")
OPENS_ITEM = re.compile(r"(?::|;)\s*(?:(?:and|or)\s+)?\(\w{1,4}\)\s*$")
APPLY = re.compile(r"\b(?:shall|may|should)?\s*apply\b")
NATIONAL = re.compile(r"\bMember States?\b[^.;]{0,60}\bmay\b")
NOT_THE_ACT = re.compile(
    r"\bThis (?:Directive|Regulation|Decision) (?:shall|does) not apply\b", re.IGNORECASE
)
LINKED = re.compile(r"\s*(?:,|and|or|,\s*(?:and|or))?\s*")


class Link(NamedTuple):
    """One occurrence of a citation in the text, with what it does."""

    source: str
    target: str
    points: tuple[str, ...]
    place: str
    act: str
    effect: str
    status: str
    cue: str  # the words that show the effect
    start: int
    end: int
    sentence: tuple[int, int]
    national: bool  # only where a Member State has chosen it

    @property
    def inside(self) -> bool:
        return not self.act and self.status in (RESOLVED, PENDING)


def sentences(text: str) -> list[tuple[int, int]]:
    ends = [(m.start(), m.end()) for m in SENTENCE.finditer(text)]
    starts = [0, *(b for _, b in ends)]
    return list(zip(starts, [*(a for a, _ in ends), len(text)], strict=True))


def _runs(text: str, found: Sequence[Citation]) -> list[tuple[int, int]]:
    """For each citation, from the first to the last of the list it stands in: "Articles 5 and 6"."""
    runs: list[list[int]] = []
    for i, c in enumerate(found):
        before = found[i - 1] if i else None
        joined = before and before.act == c.act and before.status != PENDING != c.status
        gap = text[before.end : c.start] if joined else ""
        # "except as provided for in Article X and in Article Y". A new
        # phrase such as "and in accordance with" starts its own scope.
        parallel = joined and gap.strip() in ("and in", "or in") and text.endswith(" in ", 0, before.start)
        if joined and (before.start == c.start or LINKED.fullmatch(gap) or parallel):
            runs[-1].append(i)
        else:
            runs.append([i])
    out = {i: (found[r[0]].start, max(found[j].end for j in r)) for r in runs for i in r}
    return [out[i] for i in range(len(found))]


def _listed_only(text: str, c: Citation, a: int, b: int) -> str:
    """The word "only", when the citation is on the list of what still applies."""
    m = ONLY_LISTED.search(text, a, b)
    if m and m.end() <= c.start:  # "only the following Articles shall apply: (a) Articles 1 and 2; and"
        return text[m.start() : m.end()].strip(" :")
    m = ONLY.search(text, a, b)
    stop = APPLY.search(text, m.end(), b) if m else None
    listed = m and stop and m.end() <= c.start and c.end <= stop.start()
    return text[m.start() : m.end()].strip() if listed else ""


def _effect(text: str, c: Citation, run: tuple[int, int], a: int, b: int) -> tuple[str, str]:
    """(effect, the words that show it) inside the sentence from `a` to `b`."""
    before, after = text[a : run[0]], text[run[1] : b]
    if words := _listed_only(text, c, a, b):
        return ONLY_THESE, words
    found = [(k, m) for k, cue in CUES if (m := cue.search(before))]
    strong = next((x for x in found if x[0] not in (RELIES, DEFINES, CONDITION)), None)
    if strong:
        return strong[0], strong[1][0].strip()
    if NONE_LISTED.search(before) and OPENS_ITEM.search(before):
        return DISAPPLIES, NONE_LISTED.search(before)[0].strip(" :")
    if m := STOPPED.match(after):
        return DISAPPLIES, m[0].strip()
    if (m := WHERE.search(before)) and (n := APPLIED.match(after)):
        return CONDITION, f"{m[0].strip()} ... {n[0].strip()}"
    if m := CHANGED.match(after):
        return AMENDS, m[0].strip()
    return (found[0][0], found[0][1][0].strip()) if found else (CITES, "")


def of_unit(home: str, text: str, s: Shape) -> list[Link]:
    text = flat(text)
    found = citations(home, text, s)
    bounds, out = sentences(text), []
    for c, run in zip(found, _runs(text, found), strict=True):
        a, b = next((x for x in bounds if x[0] <= c.start < x[1]), (0, len(text)))
        effect, cue = _effect(text, c, run, a, b)
        out.append(
            Link(home, c.target, c.points, c.place, c.act, effect, c.status, cue, c.start, c.end, (a, b),
                 bool(NATIONAL.search(text, a, b)))
        )  # fmt: skip
    return out


def links(texts: Mapping[str, str], s: Shape) -> tuple[Link, ...]:
    """Every citation of every unit. The one list everything else reads."""
    found = [x for unit, text in texts.items() for x in of_unit(unit, text, s)]
    return tuple(x._replace(effect=RESTORES) if _restores(x, texts) else x for x in found)


def _restores(x: Link, texts: Mapping[str, str]) -> bool:
    """An override of a provision that takes the whole act away brings the act back."""
    return x.effect == OVERRIDES and x.inside and bool(NOT_THE_ACT.search(texts.get(x.target, "")))


def covers(x: Link, clause: str) -> bool:
    """Does the citation name this clause, or the article it stands in?"""
    return not x.act and x.target in (clause, article(clause))
