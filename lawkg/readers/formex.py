"""FORMEX 4 to 6, the structured source of the Official Journal and of consolidated texts.

The markup says what is an article, a paragraph and a point, so nothing about depth is inferred.
A consolidated text still holds the words of a provision that was repealed, marked only by a processing
instruction. Those words are left out and named.
"""

import io
import re
import zipfile
from collections.abc import Iterator

from lxml import etree

from ..document import ANNEX, ARTICLE, END, ITEM, LOST, PARAGRAPH, PART, TEXT, TITLE, Block

SECTORS = {"DIR": "L", "REG": "R", "DEC": "D"}
SKIP = {"NOTE", "GR.NOTES", "BIB.INSTANCE", "TI.ART", "STI.ART", "NO.PARAG"}
FLOW = {"P", "LIST", "ITEM", "NP", "ALINEA", "TBL", "GR.SEQ", "DLIST", "FORMULA", "FORMULA.S", "INCL.ELEMENT",
        "TITLE", "CONTENTS", "NOTE", "GR.NOTES", "DIVISION", "SUBDIV"}  # fmt: skip
GAPS = {"CELL", "ROW", "TXT", "NO.P", "TI", "STI", "ARTICLE", "TI.ART", "STI.ART", "PARAG", "NO.PARAG"}
PARTS = re.compile(r"^(?:PART\s+)?(?P<label>[IVX]+|[A-Z])\.?$", re.IGNORECASE)
LARGEST = 200_000_000


def _parse(data: bytes) -> etree._Element:
    safe = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    return etree.fromstring(data, safe)


def _files(data: bytes) -> list[etree._Element]:
    if data[:4] != b"PK\x03\x04":
        return [_parse(data)]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > LARGEST:
            raise ValueError("The archive unpacks to too much")
        return [_parse(z.read(n)) for n in sorted(z.namelist()) if n.lower().endswith(".xml")]


def _date(text: str) -> str:
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}"


def _identity(roots: list[etree._Element]) -> tuple[str, str, str]:
    cons = next((r for r in roots if r.tag == "CONS.ACT"), None)
    if cons is not None:
        day, base = (
            cons.find(".//CONS.DOC/BIB.INSTANCE/DATE").get("ISO"),
            cons.findtext(".//FAM.COMP/BIB.DATA/NO.CELEX"),
        )
        return f"0{base[1:]}-{day}", _date(day), cons.findtext(".//LG.DOC").lower()
    act = next((r for r in roots if r.tag == "ACT"), None)
    if act is None:
        raise ValueError("No act in this FORMEX file")
    number = act.find(".//BIB.INSTANCE/NO.DOC")
    out = next((r for r in roots if r.tag == "DOC"), None)
    kind = out.findtext(".//LEGAL.VALUE") if out is not None else None
    if number is None or kind not in SECTORS:
        raise ValueError("The FORMEX file does not say which act it holds")
    day = out.find(".//PUBLICATION.REF/DATE").get("ISO")
    celex = f"3{number.findtext('YEAR')}{SECTORS[kind]}{int(number.findtext('NO.CURRENT')):04d}"
    return celex, _date(day), out.findtext(".//LG.OJ").lower()


def _grouped(digits: str) -> str:
    """75000 is printed as 75 000."""
    whole, comma, rest = digits.partition(",")
    return (f"{int(whole):,}".replace(",", " ") if whole.isdigit() else whole) + comma + rest


class _Reader:
    def __init__(self) -> None:
        self.page = ""
        self.gone = ""  # the act that repealed the words being read

    def note(self, el: etree._Element) -> None:
        """A new page, or the start or end of words that were repealed."""
        said = el.text or ""
        if el.target == "PAGE" and (m := re.search(r"\d+", said)):
            self.page = m[0]
        elif el.target == "CLG.MDFO" and 'ACTION="DELETED"' in said:
            by = re.search(r'ACTIVE\.DOC="([^"]+)"', said)
            self.gone = by[1] if by else "an act not named"
        elif el.target == "CLG.MDFC":
            self.gone = ""

    def children(self, el: etree._Element) -> Iterator[tuple[etree._Element | None, str]]:
        """Each child in force, and the words after it. None where the child itself is not to be read."""
        for c in el:
            if isinstance(c, etree._ProcessingInstruction):
                self.note(c)
            live = isinstance(c.tag, str) and not self.gone
            yield (c if live else None), ("" if self.gone else c.tail or "")

    def words(self, el: etree._Element) -> str:
        """Everything printed inside, on one line, without footnotes."""
        if el is None or el.tag in ("NOTE", "GR.NOTES"):
            return ""
        if el.tag in ("QUOT.START", "QUOT.END"):
            return chr(int(el.get("CODE", "2018"), 16))
        if el.tag == "FT" and el.get("TYPE") == "NUMBER":
            return _grouped((el.text or "").strip())
        gap = " " if el.tag in FLOW | GAPS else ""
        return gap + (el.text or "") + "".join(self.words(c) + tail for c, tail in self.children(el)) + gap

    def at(self, el: etree._Element) -> str:
        """Page of the journal and place in the file."""
        path = el.getroottree().getpath(el)
        return f"p{self.page}:{path}" if self.page else path

    def flow(self, el: etree._Element, depth: int) -> Iterator[Block]:
        """Words and lists of a mixed element, in order."""
        text = el.text or ""
        for c, tail in self.children(el):
            if c is not None and c.tag in FLOW - SKIP:  # a footnote does not end a sentence
                if text.strip():
                    yield Block(TEXT, "", text, depth, self.at(el))
                text = ""
                yield from self.block(c, depth)
            else:
                text += self.words(c)
            text += tail
        if text.strip():
            yield Block(TEXT, "", text, depth, self.at(el))

    def block(self, el: etree._Element, depth: int) -> Iterator[Block]:
        if el.tag in SKIP:
            return
        if el.tag == "NP":
            yield from self.numbered(el, depth + 1)
        elif el.tag in ("TBL", "DLIST"):
            yield Block(TEXT, "", self.words(el), depth, self.at(el))
        elif el.tag in ("FORMULA", "FORMULA.S", "INCL.ELEMENT"):
            yield Block(LOST, "", "a formula or a picture is not read", depth, self.at(el))
        elif el.tag == "GR.SEQ":
            yield from self.group(el, depth)
        else:
            yield from self.flow(el, depth)

    def numbered(self, el: etree._Element, depth: int) -> Iterator[Block]:
        label, first = self.words(el.find("NO.P")).strip(), True
        text = el.find("TXT")
        for b in self.flow(text, depth) if text is not None else ():
            yield (b._replace(kind=ITEM, label=label, at=self.at(el)) if first and b.kind == TEXT else b)
            first = False
        if first:
            yield Block(ITEM, label, "", depth, self.at(el))
        for c, _ in self.children(el):
            if c is not None and c.tag not in ("NO.P", "TXT"):
                yield from self.block(c, depth)

    def group(self, el: etree._Element, depth: int) -> Iterator[Block]:
        """A headed group of an annex. Only one with a number of its own is a part of the law."""
        number, title = el.find("NO.GR.SEQ"), el.find("TITLE")
        label = self.words(number).strip() if number is not None else ""
        words = ""
        if title is not None:
            np = title.find("TI/NP")
            if np is not None:
                label, words = (self.words(np.find("NO.P")).strip(), self.words(np.find("TXT")))
            else:
                words = self.words(title).strip()
                if m := re.match(r"PART\s+([IVX]+|[A-Z])\b", words):
                    label, words = m[0], words[m.end() :]
        if label and PARTS.match(label):
            yield Block(PART, re.sub(r"^PART\s+", "", label, flags=re.IGNORECASE), words, 0, self.at(el))
        elif words.strip() or label:
            yield Block(TEXT, "", f"{label} {words}", depth, self.at(el))
        for c, _ in self.children(el):
            if c is not None and c.tag not in ("TITLE", "NO.GR.SEQ"):
                yield from self.block(c, depth)

    def article(self, el: etree._Element) -> Iterator[Block]:
        yield Block(
            ARTICLE, re.sub(r"^\s*Article\s+", "", self.words(el.find("TI.ART"))).strip(), at=self.at(el)
        )
        if (title := el.find("STI.ART")) is not None:
            yield Block(TITLE, "", self.words(title), at=self.at(title))
        for c in el:
            if not self.live(c):
                yield from self.repealed(c)
            elif c.tag == "PARAG":
                yield Block(PARAGRAPH, self.words(c.find("NO.PARAG")).strip(), at=self.at(c))
                for x, _ in self.children(c):
                    if x is not None and x.tag != "NO.PARAG":
                        yield from self.block(x, 0)
            elif c.tag not in ("TI.ART", "STI.ART"):
                yield from self.block(c, 0)

    def live(self, el: etree._Element) -> bool:
        if isinstance(el, etree._ProcessingInstruction):
            self.note(el)
        return isinstance(el.tag, str) and not self.gone

    def repealed(self, el: etree._Element) -> Iterator[Block]:
        if isinstance(el.tag, str) and self.gone:
            head = next((x for x in (el.find("TI.ART"), el.find("NO.PARAG")) if x is not None), None)
            name = " ".join("".join(head.itertext()).split()) if head is not None else el.tag
            yield Block(LOST, "", f"{name} was repealed by {self.gone} and is left out", at=self.at(el))

    def terms(self, el: etree._Element) -> Iterator[Block]:
        """Articles in order. An article quoted from an act that is being amended is not one of them."""
        for c in el:
            if not self.live(c):
                yield from self.repealed(c)
            elif c.tag == "ARTICLE":
                yield from self.article(c)
            elif c.tag == "DIVISION":
                yield from self.terms(c)

    def annex(self, el: etree._Element) -> Iterator[Block]:
        title = el.find("TITLE")
        head = re.search(r"ANNEX\s*([IVX]*|[A-Z])\b", self.words(title)) if title is not None else None
        yield Block(ANNEX, head[1] if head else "", at=self.at(el))
        if title is not None and (sub := title.find("STI")) is not None:
            yield Block(TITLE, "", self.words(sub), at=self.at(sub))
        yield from self.block(el.find("CONTENTS"), 0)


def read(data: bytes) -> tuple[str, str, str, list[Block]]:
    roots, reader, out = _files(data), _Reader(), []
    celex, edition, language = _identity(roots)
    for root in roots:
        if (body := root.find(".//ENACTING.TERMS")) is not None:
            if (page := root.find("BIB.INSTANCE/PAGE.FIRST")) is not None:
                reader.page = page.text or ""
            out += [*reader.terms(body), Block(END)]
    for root in roots:
        for annex in [root] if root.tag == "ANNEX" else root.iter("CONS.ANNEX"):
            if (page := annex.find("BIB.INSTANCE/PAGE.FIRST")) is not None:
                reader.page = page.text or ""
            out += [*reader.annex(annex), Block(END)]
    return celex, edition, language, out
