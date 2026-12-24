"""XHTML of the EU Publications Office: pages of the Official Journal, old and new, and consolidated texts.

Points are nested tables in the first and nested grids in the second. Both show the depth.
"""

import re
from collections.abc import Iterator

from lxml import html

from ..document import ANNEX, ARTICLE, END, ITEM, LOST, PARAGRAPH, PART, TEXT, TITLE, Block, flat

MARK = re.compile(r"^(?:\(?[a-z]{1,5}\)|\(?\d{1,3}[a-z]?\)|\d{1,3}\.|[—–-]|\([A-Z]\))$")
NUMBERED = re.compile(r"^(\d+[a-z]?\.)\s+(?=\S)")
PART_HEAD = re.compile(r"^(?:PART\s+([IVX]+|[A-Z])\b|([IVX]+)\.(?=\s))\s*(.*)$", re.DOTALL)
HEAD = {"ti-art", "title-article-norm"}
SUBHEAD = {"sti-art", "stitle-article-norm"}
ANNEXES = {"doc-ti", "title-annex-1", "ti-annex"}
CHAPTERS = {"ti-section-1", "ti-section-2", "title-division-1", "title-division-2"}
GROUPS = {"ti-grseq-1", "title-gr-seq-level-1", "title-gr-seq-level-2", "title-annex-2", "ti-tbl"}
NOISE = {"note", "footnote", "modref", "arrow", "reference", "disclaimer", "separator-annex"}
KIND = {"DIRECTIVE": "L", "REGULATION": "R", "DECISION": "D"}


def _classes(el: html.HtmlElement) -> set[str]:
    """Without the prefix that newer pages put on every class."""
    return {c.removeprefix("oj-") for c in (el.get("class") or "").split()}


def words(el: html.HtmlElement) -> str:
    """What is printed inside, without footnote marks and the arrows of an amendment."""
    if not isinstance(el.tag, str) or el.tag in ("script", "style", "img", "hr"):
        return ""
    link = el.get("href", "")
    if link.startswith("#") and re.fullmatch(r"\(?\s*[\d*]+\s*\)?", flat(el.text_content())):
        return "" if "(" in el.text_content() else "\0"  # the brackets may stand outside the link
    if _classes(el) & NOISE:
        return ""
    gap = " " if el.tag in ("p", "div", "td", "tr", "table", "br", "li") else ""
    return gap + (el.text or "") + "".join(words(c) + (c.tail or "") for c in el) + gap


def _plain(el: html.HtmlElement) -> str:
    text = re.sub(r"\(\s*\0\s*\)", "", words(el)).replace("\0", "")
    return re.sub(r"\s+([;.,])(?=\s|$)", r"\1", flat(re.sub(r"[►▼◄](?:[BMCA]\d*)?", "", text)))


def _identity(root: html.HtmlElement) -> tuple[str, str, str]:
    text = flat(" ".join(root.itertext()))[:4000]
    if m := re.search(r"\b(0\d{4}[LRD]\d{4}) — ([A-Z]{2}) — (\d\d)\.(\d\d)\.(\d{4})", text):
        return f"{m[1]}-{m[5]}{m[4]}{m[3]}", f"{m[5]}-{m[4]}-{m[3]}", m[2].lower()
    day = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", text)
    act = re.search(r"\b(DIRECTIVE|REGULATION|DECISION)\s+\(?(?:E[CU]\)\s+)?(?:No\s+)?(\d+)/(\d+)", text)
    said = re.search(r"\b(EN|FR|DE|ES|IT|NL|PL|PT)\b", text)
    if not (day and act and said):
        raise ValueError("The page does not say which act and edition it holds")
    year, number = (act[2], act[3]) if len(act[2]) == 4 else (act[3], act[2])
    return (
        f"3{year}{KIND[act[1]]}{int(number):04d}",
        f"{day[3]}-{int(day[2]):02d}-{int(day[1]):02d}",
        said[1].lower(),
    )


class _Reader:
    def __init__(self) -> None:
        self.place = ""  # before | article | annex
        self.quoted = False

    def at(self, el: html.HtmlElement) -> str:
        near = next((e.get("id") for e in (el, *el.iterancestors()) if e.get("id")), "")
        return f"#{near}:{el.getroottree().getpath(el)}"

    def walk(self, el: html.HtmlElement, depth: int) -> Iterator[Block]:
        if not isinstance(el.tag, str) or _classes(el) & NOISE:
            return
        kinds = _classes(el)
        if el.tag == "img" and self.place:
            yield Block(LOST, "", "a formula or a picture is not read", depth, self.at(el))
        elif kinds & HEAD and (m := re.fullmatch(r"Article (\d+[a-z]?)", _plain(el))):
            self.place, self.quoted = "article", False
            yield Block(ARTICLE, m[1], at=self.at(el))
        elif kinds & HEAD | kinds & SUBHEAD and self.quoted:
            yield Block(TEXT, "", _plain(el), depth, self.at(el))
        elif kinds & HEAD:  # an article quoted from an act this one amends
            self.quoted = True
            yield Block(TEXT, "", _plain(el), depth, self.at(el))
        elif kinds & SUBHEAD:
            yield Block(TITLE, "", _plain(el), at=self.at(el))
        elif kinds & ANNEXES and re.match(r"ANNEX\b", _plain(el)):
            self.place = "annex"
            yield Block(ANNEX, _plain(el).removeprefix("ANNEX").strip().split(" ")[0], at=self.at(el))
        elif kinds & CHAPTERS or "final" in kinds or "signatory" in kinds:
            if self.place == "article":
                self.place = ""
                yield Block(END)
        elif not self.place:
            for c in el:
                yield from self.walk(c, depth)
        elif el.tag == "table":
            yield from self.table(el, depth)
        elif "grid-container" in kinds:
            yield from self.item(el, el.xpath("./*"), depth)
        elif "no-parag" in kinds:
            yield Block(PARAGRAPH, _plain(el), at=self.at(el))
        elif el.tag == "p" or not any(isinstance(c.tag, str) and self.holds(c) for c in el):
            yield from self.line(el, depth, kinds)
        else:
            for c in el:
                yield from self.walk(c, depth)

    def holds(self, el: html.HtmlElement) -> bool:
        return el.tag in ("p", "div", "table", "tr", "td", "tbody") or "no-parag" in _classes(el)

    def line(self, el: html.HtmlElement, depth: int, kinds: set[str]) -> Iterator[Block]:
        text = _plain(el)
        if el.xpath(".//img"):
            yield Block(LOST, "", "a formula or a picture is not read", depth, self.at(el))
        if text.startswith("Done at "):
            self.place = ""
            yield Block(END)
        elif not text:
            return
        elif self.quoted:  # its paragraphs belong to the other act as well
            self.quoted = not text.endswith(("’", "’."))
            yield Block(TEXT, "", text, depth, self.at(el))
        elif self.place == "article" and not depth and (m := NUMBERED.match(text)):
            yield Block(PARAGRAPH, m[1], text[m.end() :], at=self.at(el))
        elif self.place == "annex" and not depth and (m := PART_HEAD.match(text)):
            yield Block(PART, (m[1] or m[2]) + ("." if m[2] else ""), m[3], at=self.at(el))
        else:
            yield Block(TEXT, "", text, depth, self.at(el))

    def table(self, el: html.HtmlElement, depth: int) -> Iterator[Block]:
        rows = el.xpath("./tr | ./tbody/tr | ./thead/tr")
        cells = [r.xpath("./td | ./th") for r in rows]
        if rows and all(len(c) == 2 and MARK.match(_plain(c[0])) for c in cells):
            for row, pair in zip(rows, cells, strict=True):
                yield from self.item(row, pair, depth)
        else:
            yield Block(TEXT, "", _plain(el), depth, self.at(el))

    def item(self, el: html.HtmlElement, pair: list, depth: int) -> Iterator[Block]:
        label, first = _plain(pair[0]), True
        for rest in pair[1:]:
            for b in self.walk(rest, depth + 1):
                yield (b._replace(kind=ITEM, label=label) if first and b.kind == TEXT else b)
                first = False
        if first:
            yield Block(ITEM, label, "", depth + 1, self.at(el))


def read(data: bytes) -> tuple[str, str, str, list[Block]]:
    root = html.fromstring(data, parser=html.HTMLParser(encoding="utf-8", no_network=True))
    reader, body = _Reader(), root.find("body")
    return *_identity(root), [*reader.walk(root if body is None else body, 0), Block(END)]
