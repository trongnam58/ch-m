"""PDF of the Official Journal, L series, one column, with a text layer. No other layout is read.

A page shows words and places, not structure. Which level a mark belongs to is inferred from the order
of the marks, and every inference that has a rival is reported. Prefer FORMEX or XHTML when they exist.
"""

import re
from collections.abc import Iterator
from typing import NamedTuple

import pymupdf

from ..document import (
    ANNEX,
    ARTICLE,
    END,
    ITEM,
    LOST,
    PARAGRAPH,
    PART,
    TEXT,
    TITLE,
    Block,
    bare,
    flat,
    follows,
)

KIND = {"DIRECTIVE": "L", "REGULATION": "R", "DECISION": "D"}
RUNNING = re.compile(r"Official Journal of the European Union")
HEADER = re.compile(
    r"(?:EN\s*|[LC] \d+/\d+\s*|\d{1,2}\.\d{1,2}\.\d{4}\s*|Official Journal of the European Union\s*)+"
)
BROKEN = "\u00ad"
MARK = re.compile(r"^(\([a-z]{1,5}\)|\(\d{1,3}[a-z]?\)|[—–])\s+")
NUMBERED = re.compile(r"^(\d+[a-z]?\.)\s+")
NOTE_SIZE = 0.93  # a footnote is set smaller than the text around it
KEEP_HYPHEN = frozenset(
    ("pre", "out", "open", "non", "cross", "long", "short", "third", "self", "co", "safe")
)


class Line(NamedTuple):
    text: str
    bold: bool
    italic: bool
    size: float
    at: str


def _joined(lines: list[str]) -> str:
    """A word broken at the end of a line becomes whole again. The list of prefixes is not complete."""

    def join(m: re.Match) -> str:
        return m[1] + ("-" if m[1].lower() in KEEP_HYPHEN else "") + m[2]

    text = "\n".join(x.rstrip() for x in lines)
    text = re.sub(r"(?<=\d/)\n(?=\d|E[CU]\b)", "", text)  # "2005/" and "29/EC"
    return flat(re.sub(r"([A-Za-z]+)[-\u00ad]\n([a-z]+)", join, text))


def _unmarked(spans: list[dict]) -> str:
    """The words of one line without the mark of a footnote: a raised number in brackets. A raised digit
    without brackets belongs to the words, such as the prime in the formula of 2008/48, which reads "0"."""
    body = max((s["size"] for s in spans), default=0)
    raised = [bool(s["flags"] & 1) and s["size"] < body * 0.8 and s["text"].strip().isdigit() for s in spans]
    text = "".join("\0" if r else s["text"] for s, r in zip(spans, raised, strict=True))
    left = re.sub(r"\s*\(\s*\0\s*\)", "", text)
    for span, r in zip(spans, raised, strict=True):
        left = left.replace("\0", span["text"], 1) if r else left
    return left


def _whole(lines: list[Line]) -> list[Line]:
    """A block that ends inside a word goes on in the next one."""
    out: list[Line] = []
    for x in lines:
        cut = out and out[-1].text.endswith(("-", BROKEN)) and x.text[:1].islower()
        if cut:
            out[-1] = out[-1]._replace(text=_joined([out[-1].text, x.text]))
        else:
            out.append(x)
    return [x._replace(text=x.text.rstrip(BROKEN)) for x in out]


def _lines(pdf: pymupdf.Document) -> Iterator[Line]:
    for page in pdf:
        for i, block in enumerate(page.get_text("dict", flags=0)["blocks"]):
            rows = block.get("lines", [])
            text = _joined([_unmarked(row["spans"]) for row in rows])
            if not text or HEADER.fullmatch(text):
                continue
            first = next((s for row in rows for s in row["spans"] if s["text"].strip()), None)
            font = first["font"].lower()
            bold = "bold" in font or bool(first["flags"] & 16)
            italic = "italic" in font or "oblique" in font or bool(first["flags"] & 2)
            yield Line(text, bold, italic, first["size"], f"p{page.number + 1}:b{i}")


def _identity(pdf: pymupdf.Document) -> tuple[str, str, str]:
    text = flat(pdf[0].get_text() + " " + (pdf[1].get_text() if len(pdf) > 1 else ""))
    day = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", text)
    act = re.search(r"\b(DIRECTIVE|REGULATION|DECISION)\s+\(?(?:E[CU]\)\s+)?(?:No\s+)?(\d+)/(\d+)", text)
    if not (day and act and RUNNING.search(text)):
        raise ValueError("Not a page of the Official Journal with a text layer")
    year, number = (act[2], act[3]) if len(act[2]) == 4 else (act[3], act[2])
    said = re.search(r"\b(EN|FR|DE|ES|IT)\b", text)
    edition = f"{day[3]}-{int(day[2]):02d}-{int(day[1]):02d}"
    return (f"3{year}{KIND[act[1]]}{int(number):04d}", edition, said[1].lower() if said else "en")


class _Marks:
    """The levels that are open, by the last mark of each."""

    def __init__(self) -> None:
        self.last: list[str] = []

    def place(self, mark: str, before: str) -> tuple[int, bool]:
        """(depth, had a rival). A list opens after a colon; otherwise a mark goes on where it fits."""
        label = bare(mark)
        fits = [i for i, last in enumerate(self.last, 1) if (follows(last, label) if label else last == "")]
        opens = label in ("a", "i", "1", "")
        if opens and (before.endswith(":") or not fits):
            depth = len(self.last) + 1
        elif fits:
            depth = fits[-1]
        else:
            depth = max(len(self.last), 1)
        rival = len(fits) > 1 or bool(opens and fits and depth not in fits and label)
        self.last = [*self.last[: depth - 1], label]
        return depth, rival


def _blocks(lines: list[Line]) -> Iterator[Block]:
    place, marks, before = "", _Marks(), ""
    kept, small = _without_notes(lines, _usual(lines))
    yield from (
        Block(LOST, "", f"small type left out: {x.text[:60]}", at=x.at) for x in small if "OJ " not in x.text
    )
    for line in _whole(kept):
        text = line.text
        if m := re.fullmatch(r"ANNEX(?:\s+([IVX]+|[A-Z]))?", text):
            place, marks, before = "annex", _Marks(), ""
            yield Block(ANNEX, m[1] or "", at=line.at)
        elif place != "annex" and (m := re.fullmatch(r"Article\s+(\d+[a-z]?)", text)):
            place, marks, before = "title", _Marks(), ""
            yield Block(ARTICLE, m[1], at=line.at)
        elif place == "article" and re.match(
            r"(?:CHAPTER|SECTION|TITLE)\s+[\dIVX]+$|Done at ", text, re.IGNORECASE
        ):
            place = ""
            yield Block(END)
        elif not place:
            continue
        elif place == "title" and line.bold:
            yield Block(TITLE, "", text, at=line.at)
        else:
            place = "article" if place == "title" else place
            if place == "article" and (m := NUMBERED.match(text)):
                marks = _Marks()
                yield Block(PARAGRAPH, m[1], text[m.end() :], at=line.at)
            elif (
                place == "annex"
                and (m := re.match(r"(?:PART\s+)?([IVX]+|[A-Z])(\.?)(?:\s+|$)", text))
                and (text.startswith("PART ") or re.match(r"[IVX]+\.\s", text))
            ):
                marks = _Marks()
                yield Block(PART, m[1] + m[2], text[m.end() :], at=line.at)
            elif m := MARK.match(text):
                depth, rival = marks.place(m[1], before)
                if rival:
                    yield Block(LOST, "", f"{m[1]} fits more than one level, put at {depth}", at=line.at)
                yield Block(ITEM, m[1], text[m.end() :], depth, line.at)
            else:
                yield from _plain(line, marks, before)
            before = text


def _plain(line: Line, marks: _Marks, before: str) -> Iterator[Block]:
    """Words without a mark: the rest of a sentence cut by a page, or words after a list."""
    depth = len(marks.last)
    if depth and before.endswith((".", ";")):
        yield Block(LOST, "", "words after a list, taken as part of the paragraph", at=line.at)
        depth, marks.last = 0, []
    yield Block(TEXT, "", line.text, depth, line.at)


def _without_notes(lines: list[Line], usual: float) -> tuple[list[Line], list[Line]]:
    """(words of the law, small type among the articles). Annexes are often set small as a whole."""
    out, small, annex = [], [], False
    for x in lines:
        annex = annex or x.text.startswith("ANNEX")
        (out if annex or x.size >= usual * NOTE_SIZE else small).append(x)
    return out, small


def _usual(lines: list[Line]) -> float:
    """The size most of the words of the articles are set in."""
    held: dict[float, int] = {}
    first = next((i for i, x in enumerate(lines) if re.fullmatch(r"Article\s+1", x.text)), 0)
    last = next((i for i, x in enumerate(lines) if x.text.startswith("ANNEX")), len(lines))
    for x in lines[first:last] or lines:
        held[round(x.size, 1)] = held.get(round(x.size, 1), 0) + len(x.text)
    return max(held, key=held.__getitem__)


def read(data: bytes) -> tuple[str, str, str, list[Block]]:
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        identity, lines = _identity(pdf), list(_lines(pdf))
    return *identity, [*_blocks(lines), Block(END)]
