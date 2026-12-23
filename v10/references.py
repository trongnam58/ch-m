"""Which provision a citation means, and which provisions may switch a clause off.

The graph of the law keeps a citation as one plain edge. Two things get lost that way. Some
citations name an article of another act. And "only Articles 1 to 3 and 6 shall apply" is an
exception to every article it leaves out, to which no edge can lead. Both are read here from the
words of the law. Everything found is a candidate for a person to confirm. The file of the law is
never changed, because v9.0 reads it too.
"""

import re
from collections.abc import Callable, Iterable, Iterator
from functools import cache
from typing import NamedTuple

from lawkg import source

OWN_ACT = "2008/48"
ITEM = r"\d+[a-z]?(?:\s?\(\d+\))?(?:\([a-z]+\))*"
MORE = r"\(\d+\)(?:\([a-z]+\))*|\([a-z]\)"
JOIN = r"(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|to)\s+)"
CITATION = re.compile(
    rf"\b(?P<word>Articles?|[Pp]aragraphs?)\s+(?P<list>(?:{ITEM}|\(\d+\))(?:{JOIN}(?:{ITEM}|{MORE})(?!\s*(?:days|months|years)))*)"
    rf"(?P<paragraphs>,\s+paragraphs?\s+\(\d+\)(?:{JOIN}\(\d+\))*)?"
    r"|\bAnnex\s+(?P<annex>[IVX]+)\b"
)
ACT = r"(?:the\s+)?(?:Council\s+|Commission\s+)?(?:Directive|Decision|Regulation)\s+(?:\(E[CU]+\)\s*)?(?:No\s+)?(?P<act>\d+/\s?\d+)"
OF_ACT = re.compile(rf"\s*(?:of|to)\s+{ACT}")
THAT_ACT = re.compile(r"\s+(?:thereof|of that (?:Directive|Decision|Regulation))\b")
AND = re.compile(r"\s*(?:,|and|or|,\s*(?:and|or))\s*$")
PIECE = re.compile(rf"(?P<join>{JOIN})?(?P<item>{ITEM}|{MORE})")
SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z])")

LEFT_OUT, IN_PART, DISAPPLIED, OWN, WHOLE, OVERRIDES, UNREAD = (
    "không có tên trong danh sách được áp dụng",
    "chỉ một phần có tên trong danh sách được áp dụng",
    "bị nói rõ là không áp dụng",
    "điều kiện loại trừ của chính khoản này",
    "loại trừ cho cả chỉ thị",
    "vẫn áp dụng dù có khoản này",
    "có dẫn tới khoản này, chưa rõ có phải ngoại lệ không",
)
ONLY = re.compile(r"\bonly\s+(?:the provisions of\s+)?(?=Articles?\b|(?P<here>paragraphs?\s+\d))")
NOT_APPLY = re.compile(r"\bshall not apply\b")
THIS = re.compile(r"\bThis (?:provision|paragraph|obligation|Article) shall not apply\b")
DIRECTIVE = re.compile(
    r"\bThis Directive shall not apply\b|\bexempt from the application of this Directive\b"
)
DESPITE = re.compile(r"\b(?:Notwithstanding|[Bb]y way of derogation from)\b")
NATIONAL = re.compile(r"\bMember States may\b")


class Citation(NamedTuple):
    source: str
    target: str  # "Art4(2)", "AnnexI"; of `act` when that is given
    act: str  # "" for this directive
    start: int
    end: int
    part: bool  # only some points of the provision are named


class Limit(NamedTuple):
    source: str
    clause: str
    kind: str
    quote: str
    national: bool  # only if a Member State has chosen it
    status: str = "candidate"


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


@cache
def texts() -> dict[str, str]:
    """Articles, paragraphs and annexes with their own words. "" for a parent of paragraphs."""
    nodes = source.policy()["policy"]["nodes"]
    return {n["id"]: n["props"].get("text", "") for n in nodes if n["label"] != "LegalConcept"}


def article(unit: str) -> str:
    return unit.split("(")[0]


def children(unit: str) -> list[str]:
    return [u for u in texts() if u.startswith(unit + "(")]


def node(target: str) -> str | None:
    """The unit of the graph that holds a cited provision. Article 3 has no paragraphs, for example."""
    return next((u for u in (target, article(target)) if u in texts()), None)


def _numbers(piece: str) -> tuple[str, str, bool]:
    number = re.match(r"\d+[a-z]?", piece)
    paragraph = re.search(r"\((\d+)\)", piece)
    return (
        number.group() if number else "",
        paragraph.group(1) if paragraph else "",
        bool(re.search(r"\([a-z]", piece)),
    )


def _span(first: str, last: str) -> list[str]:
    if first.isdigit() and last.isdigit() and int(first) < int(last):
        return [str(n) for n in range(int(first) + 1, int(last) + 1)]
    return [last]


def _listed(text: str) -> Iterator[tuple[str, str, bool]]:
    """(article, paragraph, part) of "4(2)(a) to (c), 6 and 9 to 11"."""
    number = paragraph = ""
    for m in PIECE.finditer(text):
        new, below, part = _numbers(m["item"])
        to = (m["join"] or "").strip() == "to"
        if new:
            both = to and number and not below and not paragraph
            for n in _span(number, new) if both else [new]:
                yield n, below, part
            number, paragraph = new, below
        elif below:
            for p in _span(paragraph, below) if to and paragraph else [below]:
                yield number, p, part
            paragraph = below


def _targets(m: re.Match, home: str) -> list[tuple[str, bool]]:
    if m["annex"]:
        return [(f"Annex{m['annex']}", False)]
    if m["word"].lower().startswith("paragraph"):
        return [(f"{article(home)}({n or p})", part) for n, p, part in _listed(m["list"])]
    if m["paragraphs"]:
        number = _numbers(m["list"])[0]
        return [(f"Art{number}({p})", False) for p in re.findall(r"\((\d+)\)", m["paragraphs"])]
    return [(f"Art{n}" + (f"({p})" if p else ""), part) for n, p, part in _listed(m["list"])]


def citations(home: str, text: str) -> list[Citation]:
    """Every provision named in `text`, which is the text of unit `home`."""
    text = flat(text)
    found = list(CITATION.finditer(text))
    acts, named = [""] * len(found), ""
    for i, m in enumerate(found):
        if of := OF_ACT.match(text, m.end()):
            named = acts[i] = of["act"].replace(" ", "")
        elif THAT_ACT.match(text, m.end()):
            acts[i] = named
    for i in range(len(found) - 2, -1, -1):
        between = text[found[i].end() : found[i + 1].start()]
        if not acts[i] and acts[i + 1] and AND.fullmatch(between) and found[i]["word"] != "paragraphs":
            acts[i] = acts[i + 1]  # "Article 5a and Article 7 of Decision ..."
    return [
        Citation(home, target, "" if act == OWN_ACT else act, m.start(), m.end(), part)
        for m, act in zip(found, acts, strict=True)
        for target, part in _targets(m, home)
    ]


@cache
def all_citations() -> tuple[Citation, ...]:
    return tuple(c for unit, text in texts().items() for c in citations(unit, text))


def wrong_edges() -> list[dict]:
    """References of the graph whose words name another act, and never this one."""
    inside = {(c.source, node(c.target)) for c in all_citations() if not c.act}
    # The graph read "Article 5a(1)" of the other act as Article 5.
    outside = {
        (c.source, unit): c.act
        for c in all_citations()
        if c.act
        for unit in (c.target, re.sub(r"[a-z]$", "", article(c.target)))
    }
    return [
        {**e, "act": outside[key]}
        for e in source.policy()["policy"]["edges"]
        if e["type"] == "REFERS_TO" and (key := (e["source"], e["target"])) in outside.keys() - inside
    ]


def _sentences(text: str) -> list[str]:
    return SENTENCE.split(flat(text))


def _covers(cited: Citation, clause: str) -> bool:
    return not cited.act and cited.target in (clause, article(clause))


def _only(unit: str, sentence: str, clause: str) -> str | None:
    """What a sentence "only Articles ... shall apply" says of a clause it does or does not name."""
    m = ONLY.search(sentence)
    if not m or (m["here"] and article(unit) != article(clause)):
        return None
    named = [c for c in citations(unit, sentence) if c.start >= m.end()]
    hits = [c for c in named if _covers(c, clause)]
    if not hits:
        below = any(article(c.target) == clause and not c.act for c in named)
        return IN_PART if below else LEFT_OUT
    return IN_PART if all(c.part for c in hits) else None


def _said(unit: str, sentence: str, clause: str) -> str | None:
    if kind := _only(unit, sentence, clause):
        return kind
    if DIRECTIVE.search(sentence):
        return WHOLE
    if THIS.search(sentence):
        return OWN if unit == clause else None
    hits = [c for c in citations(unit, sentence) if _covers(c, clause)]
    stop = NOT_APPLY.search(sentence)
    others = [c.start for c in citations(unit, sentence) if c.act]
    if stop and any(
        c.end <= stop.start() and not any(c.end <= o < stop.start() for o in others) for c in hits
    ):
        return DISAPPLIED
    despite = DESPITE.search(sentence)
    if despite and any(c.start >= despite.end() for c in hits):
        return OVERRIDES
    return None


def limits(clause: str) -> list[Limit]:
    """Sentences anywhere in the directive that may take `clause` out of force for some agreements."""
    return [
        Limit(unit, clause, kind, sentence, bool(NATIONAL.search(sentence)))
        for unit, text in texts().items()
        if not unit.startswith("Annex")
        for sentence in _sentences(text)
        if (kind := _said(unit, sentence, clause))
    ]


def unread(clause: str) -> list[str]:
    """Units that cite the clause and hold none of the wordings above. Article 5(3) is one: it
    replaces Article 5(1) for contracts at a distance and never says so. A reader has to look."""
    known = {x.source for x in limits(clause)} | {clause}
    citing = {c.source for c in all_citations() if _covers(c, clause)} - known
    return [u for u in texts() if u in citing and not u.startswith("Annex") and not _lists_scope(u)]


def _lists_scope(unit: str) -> bool:
    return any(ONLY.search(s) for s in _sentences(texts()[unit]))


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
    out = []
    for c in all_citations():
        if c.source == unit and not c.act and not _lists_scope(unit) and (target := node(c.target)):
            out += [target] if texts()[target].strip() else children(target)
    return list(dict.fromkeys(out))


def needs(clause: str) -> list[str]:
    """Every provision the clause relies on through its citations, directly or not."""
    return closure(clause, _cited)
