"""One shape for a law, whatever file it came from: units with their words, and points with exact ends.

A reader (readers/) turns a file into blocks: article, title, paragraph, item, text, annex, part, end.
`build` turns the blocks into a graph. Nothing here knows a file format, a model or a business log,
and nothing is looked up in the old policy file. What cannot be placed is reported, never guessed away.

Ids are paths inside one edition of one act: Art2(2a)(c)(ii), AnnexI.PartII(b), Art8(1):s2. The act, the
edition and the language are kept once, in `document`, and `uid` joins the two.
"""

import re
from collections.abc import Iterable, Sequence
from typing import NamedTuple

ARTICLE, TITLE, PARAGRAPH, ITEM, TEXT, ANNEX, PART, END, LOST = (
    "article", "title", "paragraph", "item", "text", "annex", "part", "end", "lost",
)  # fmt: skip
HOLDERS = ("Article", "Paragraph", "Annex")  # the nodes that hold words of their own
LEVELS = ("Point", "Subpoint", "Subsubpoint")
SENTENCE_END = re.compile(r"(?<=[.;])\s+(?=[A-Z‘(])")
MEANS = re.compile(
    r"(?:\([\w]+\)\s+)?(?:‘(?P<term>[^’]+)’|['\"“](?P<plain>[^'\"”]+)['\"”])"
    r"\s+(?:means?|shall mean|has the meaning)\b"
)


class Edition(NamedTuple):
    """Which text this is. Two editions of one act are two laws."""

    celex: str
    edition: str  # date of publication, or of the consolidated version, as 2008-05-22
    language: str
    media: str
    sha256: str

    @property
    def name(self) -> str:
        return f"{self.celex}@{self.edition}:{self.language}"


class Block(NamedTuple):
    kind: str
    label: str = ""  # as printed: "(a)", "2a.", "I."
    text: str = ""
    depth: int = 0  # 0 is the paragraph itself, 1 its points, 2 their points
    at: str = ""  # where in the file


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def bare(label: str) -> str:
    return re.sub(r"[^\w]", "", label)


def follows(last: str, label: str) -> bool:
    """Is `label` the next one after `last`? An inserted 2a follows 2, and 3 follows 2a."""
    a, b = (re.fullmatch(r"(\d+)([a-z]*)", x) for x in (last, label))
    if a and b:
        n, m = int(a[1]), int(b[1])
        return (m == n + 1 and not b[2]) or (m == n and b[2] > a[2])
    if re.fullmatch("[ivxl]+", last) and re.fullmatch("[ivxl]+", label) and roman(label) == roman(last) + 1:
        return True
    same = len(last) == len(label) == 1 and last.isalpha() and label.isalpha()
    return same and ord(label) == ord(last) + 1


def roman(text: str) -> int:
    value = {"i": 1, "v": 5, "x": 10, "l": 50}
    digits = [value.get(c, 0) for c in text.lower()]
    return sum(-d if any(d < e for e in digits[i + 1 : i + 2]) else d for i, d in enumerate(digits))


class _Unit:
    """The holder being filled. The only mutable thing here, and it never leaves this module."""

    def __init__(self, name: str, kind: str, label: str, parent: str | None, at: str):
        self.name, self.kind, self.label, self.parent, self.at = (name, kind, label, parent, at)
        self.title, self.text = "", ""
        self.spans: list[dict] = []
        self.open: list[dict] = []  # items not closed yet, outermost first
        self.items: list[dict] = []
        self.prefix = name  # of the next item: the annex, or its current part

    def add(self, words: str, at: str) -> int:
        words = re.sub(r"\s+([;.,])(?=\s|$)", r"\1", flat(words))  # a footnote stood before the comma
        words = re.sub(r"(?<=‘)\s+|\s+(?=’)", "", words)
        start = len(self.text) + bool(self.text)
        if words:
            self.text = f"{self.text} {words}".strip()
            self.spans.append({"start": start, "end": len(self.text), "at": at})
        return start

    def close(self, depth: int) -> None:
        """End every item deeper than `depth`."""
        while len(self.open) > depth:
            item = self.open.pop()
            item["end"] = len(self.text)


class _Builder:
    def __init__(self) -> None:
        self.units: list[_Unit] = []
        self.article: _Unit | None = None
        self.now: _Unit | None = None
        self.last: dict[tuple, str] = {}
        self.lost: list[dict] = []

    def report(self, at: str, why: str, where: str = "") -> None:
        self.lost.append({"unit": where or (self.now.name if self.now else ""), "at": at, "why": why})

    def sequence(self, key: tuple, label: str, at: str) -> None:
        last = self.last.get(key)
        first = label in ("1", "a", "i", "I", "A")
        if not (first if last is None else follows(last.lower(), label.lower())):
            self.report(at, f"{label} does not follow {last or 'the start'}")
        self.last[key] = label

    def start(self, name: str, kind: str, block: Block, parent: str | None) -> None:
        if self.now:
            self.now.close(0)
        if any(u.name == name for u in self.units):
            raise ValueError(f"{name} appears twice, at {block.at}")
        self.now = _Unit(name, kind, bare(block.label), parent, block.at)
        self.units.append(self.now)

    def take(self, b: Block) -> None:
        if b.kind == END:
            if self.now:
                self.now.close(0)
            self.now = self.article = None
        elif b.kind == ARTICLE:
            self.sequence(("article",), bare(b.label), b.at)
            self.start(f"Art{bare(b.label)}", "Article", b, None)
            self.article = self.now
        elif b.kind == ANNEX:
            self.article = None
            self.start(f"Annex{bare(b.label)}", "Annex", b, None)
        elif b.kind == LOST:
            self.report(b.at, b.text)
        elif self.now is None:
            return  # title, recitals, signatures
        elif b.kind == TITLE:
            self.now.title = flat(f"{self.now.title} {b.text}")
        elif b.kind == PARAGRAPH and self.article:
            self.sequence((self.article.name,), bare(b.label), b.at)
            self.start(f"{self.article.name}({bare(b.label)})", "Paragraph", b, self.article.name)
            self.now.add(f"{b.label} {b.text}", b.at)
        elif b.kind == PART:
            self.part(b)
        elif b.kind == ITEM:
            self.item(b)
        else:
            self.now.close(b.depth)
            self.now.add(b.text, b.at)

    def part(self, b: Block) -> None:
        unit = self.now
        unit.close(0)
        name = f"{unit.name}.Part{bare(b.label)}"
        start = unit.add(f"{b.label} {b.text}", b.at)
        if any(i["id"] == name for i in unit.items):
            return self.report(b.at, f"a second {name}")
        for i in unit.items:
            if i["kind"] == "AnnexPart" and i["end"] is None:
                i["end"] = max(start - 1, i["start"])
        unit.prefix = name
        unit.items.append(
            {"id": name, "kind": "AnnexPart", "label": bare(b.label), "parent": unit.name, "start": start,
             "end": None, "at": b.at}
        )  # fmt: skip

    def item(self, b: Block) -> None:
        unit, depth = self.now, max(b.depth, 1)
        if depth > len(unit.open) + 1:
            self.report(b.at, f"{b.label} skips a level")
            depth = len(unit.open) + 1
        unit.close(depth - 1)
        parent = unit.open[-1]["id"] if unit.open else unit.prefix
        label = bare(b.label)
        beside = [i for i in unit.items if i["parent"] == parent]
        if label:
            name = f"{parent}({label})"
        else:  # a dash has no name in the law, only a place
            name = f"{parent}-{sum(not i['label'] for i in beside) + 1}"
        start = unit.add(f"{b.label} {b.text}", b.at)
        if any(i["id"] == name for i in unit.items):
            number = 1 + sum(i["id"].split("#")[0] == name for i in unit.items)
            self.report(b.at, f"a second {name}, kept as {name}#{number}")
            name = f"{name}#{number}"
        elif label:
            self.sequence((parent, "item"), label, b.at)
        kind = "Indent" if not label else LEVELS[min(depth, 3) - 1]
        made = {
            "id": name,
            "kind": kind,
            "label": label,
            "parent": parent,
            "start": start,
            "end": None,
            "at": b.at,
        }
        unit.items.append(made)
        unit.open.append(made)


def _sentences(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence of a unit. The number of a paragraph is no sentence."""
    out, at = [], 0
    for m in [*SENTENCE_END.finditer(text), None]:
        end = m.start() if m else len(text)
        if text[at:end].strip() and not re.fullmatch(r"\d+[a-z]?\.", text[at:end]):
            out.append((at, end))
            at = m.end() if m else end
    return out


def _nodes(unit: _Unit) -> tuple[list[dict], list[dict]]:
    if unit.items and unit.items[-1]["end"] is None or any(i["end"] is None for i in unit.items):
        unit.items = [{**i, "end": len(unit.text) if i["end"] is None else i["end"]} for i in unit.items]
    tops = [i for i in unit.items if i["parent"] == unit.name and i["kind"] != "AnnexPart"]
    props = {
        "number": unit.label, "title": unit.title, "text": unit.text, "at": unit.at, "spans": unit.spans,
        "point_offsets": {i["label"]: i["start"] for i in tops if i["label"]},
    }  # fmt: skip
    nodes = [{"id": unit.name, "label": unit.kind, "props": props}]
    edges = []
    if unit.parent:
        edges.append({"source": unit.parent, "target": unit.name, "type": "HAS_PARAGRAPH", "props": {}})
    for i in unit.items:
        nodes.append({"id": i["id"], "label": i["kind"], "props": _item(unit, i)})
        kind = "HAS_PART" if i["kind"] == "AnnexPart" else "HAS_POINT"
        edges.append({"source": i["parent"], "target": i["id"], "type": kind, "props": {}})
    for n, (a, b) in enumerate(_sentences(unit.text), 1):
        nodes.append(
            {
                "id": f"{unit.name}:s{n}",
                "label": "Sentence",
                "props": {"unit": unit.name, "start": a, "end": b},
            }
        )
        edges.append(
            {"source": unit.name, "target": f"{unit.name}:s{n}", "type": "HAS_SENTENCE", "props": {}}
        )
    return nodes, edges


def _item(unit: _Unit, item: dict) -> dict:
    """`lead`: where the opening words are that a point completes, outermost first."""
    chain, above = [], item
    while True:
        beside = [i for i in unit.items if i["parent"] == above["parent"] and i["kind"] != "AnnexPart"]
        outer = next((i for i in unit.items if i["id"] == above["parent"]), None)
        start = outer["start"] if outer else 0
        if beside and beside[0]["start"] > start:
            chain.insert(0, [start, beside[0]["start"] - 1])
        if outer is None:
            break
        above = outer
    keep = ("start", "end", "at")
    return {"unit": unit.name, "marker": item["label"], **{k: item[k] for k in keep}, "lead": chain}


def _terms(nodes: Sequence[dict]) -> tuple[list[dict], list[dict]]:
    """Each defined term, the point that defines it, and the units that use it."""
    texts = {n["id"]: n["props"]["text"] for n in nodes if n["label"] in HOLDERS}
    made, edges = {}, []
    for n in nodes:
        if n["label"] not in ("Point", "Subpoint"):
            continue
        p = n["props"]
        words = texts[p["unit"]][p["start"] : p["end"]]
        if not (m := MEANS.match(words)):
            continue
        term = (m["term"] or m["plain"]).strip()
        name = f"Concept:{term.lower()}"
        body = words[m.end() :].strip(" :;.")
        props = {"term": term.lower(), "definition": body, "unit": p["unit"], "point": n["id"]}
        made.setdefault(name, {"id": name, "label": "LegalConcept", "props": props})
        edges += [{"source": s, "target": name, "type": "DEFINES", "props": {}} for s in (n["id"], p["unit"])]
    for name, concept in made.items():
        used = re.compile(rf"(?<!\w){re.escape(concept['props']['term'])}(?:s|es)?(?!\w)", re.IGNORECASE)
        edges += [
            {"source": u, "target": name, "type": "MENTIONS", "props": {}}
            for u, t in texts.items()
            if u != concept["props"]["unit"] and used.search(t)
        ]
    return list(made.values()), edges


def build(edition: Edition, blocks: Iterable[Block]) -> dict:
    """{document, nodes, edges, unresolved}. A candidate: nobody has confirmed that it is complete."""
    b = _Builder()
    for block in blocks:
        b.take(block)
    b.take(Block(END))
    if not any(u.kind == "Article" for u in b.units):
        raise ValueError("No article found: this layout is not supported")
    nodes, edges = [], []
    for unit in b.units:
        more, links = _nodes(unit)
        nodes += more
        edges += links
    held = {n["props"].get("parent") for n in nodes} | {u.parent for u in b.units}
    lost = [
        *b.lost,
        *(
            {"unit": u.name, "at": u.at, "why": "no words found"}
            for u in b.units
            if not u.text and u.name not in held
        ),
    ]
    terms, uses = _terms(nodes)
    about = {**edition._asdict(), "uid": edition.name, "status": "candidate"}
    return {"document": about, "nodes": nodes + terms, "edges": edges + uses, "unresolved": lost}
