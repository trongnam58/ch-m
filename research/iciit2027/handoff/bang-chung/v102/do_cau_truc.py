"""C1, structure: the units and points of the graph against a count made straight from the FORMEX markup.

    python -B -X utf8 <this file> <folder with *.fmx4.zip and the other formats>

The count reads tags only (ARTICLE, PARAG, NO.PARAG, NO.P) and shares no code with lawkg/readers. The mark-up
is that of the Publications Office, so it is a fair key for structure and says nothing about meaning.
"""

import hashlib
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))

from v10 import importing
from v10.__main__ import _audit

NAMES = ("32008L0048", "02008L0048-20190726", "32011L0083", "32014L0017", "32023L2225")
SHAPES = (".fmx4.zip", ".xhtml", ".pdf")


def words(node: ElementTree.Element) -> str:
    return re.sub(r"[^0-9a-z(]", "", "".join(node.itertext()).lower())


def outer(node: ElementTree.Element, tag: str, inside: tuple[str, ...]) -> list:
    """Descendants with this tag, without those inside a quoted text or a note."""
    out = []
    for x in node:
        if x.tag == tag:
            out.append(x)
        if x.tag not in inside:
            out += outer(x, tag, inside)
    return out


def marks(path: Path) -> tuple[set[str], Counter]:
    """(units such as Art5(1) or Art3, unit -> labels of its points at any level)"""
    units, points = set(), Counter()
    skip = ("QUOT.S", "NOTE", "ANNEX", "PREAMBLE")
    with zipfile.ZipFile(path) as z:
        roots = [
            ElementTree.fromstring(z.read(n))
            for n in z.namelist()
            if n.endswith(".xml")
        ]
    for root in roots:
        for art in outer(root, "ARTICLE", skip):
            title = "".join(art.find("TI.ART").itertext())
            name = "Art" + re.search(r"(\d+)\s*([a-z]?)\b", title).expand(r"\1\2")
            parags = outer(art, "PARAG", skip)
            for p in parags or [art]:
                no = p.find("NO.PARAG")
                unit = (
                    f"{name}({re.sub(r'[^0-9a-z]', '', ''.join(no.itertext()))})"
                    if no is not None
                    else name
                )
                units.add(unit)
                for x in outer(p, "NO.P", skip):
                    label = "".join(x.itertext()).strip()
                    if re.fullmatch(r"\(?[0-9a-z]+[).]", label):
                        points[unit, "(" + re.sub(r"[^0-9a-z]", "", label) + ")"] += 1
    return units, points


def graph(data: bytes) -> tuple[set[str], Counter]:
    made = importing.read(data, hashlib.sha256(data).hexdigest())
    kinds = ("Point", "Subpoint", "Subsubpoint")
    units = {
        n["id"]
        for n in made["nodes"]
        if n["label"] in ("Article", "Paragraph") and n["props"].get("text", "").strip()
    }
    points = Counter(
        (n["props"]["unit"], re.findall(r"\([0-9a-z]+\)", n["id"])[-1])
        for n in made["nodes"]
        if n["label"] in kinds and not n["props"]["unit"].startswith("Annex")
    )
    return units, points


def main() -> None:
    folder, out = Path(sys.argv[1]), {}
    for name in NAMES:
        units, points = marks(folder / f"{name}.fmx4.zip")
        for shape in SHAPES:
            path = folder / f"{name}{shape}"
            if not path.is_file():
                continue
            try:
                got, dots = graph(path.read_bytes())
            except ValueError as error:
                out[path.name] = {"không đọc": str(error)[:160]}
                continue
            out[path.name] = {
                "khoản hoặc điều có chữ": f"{len(units & got)}/{len(units)}",
                "thừa khoản": sorted(got - units),
                "thiếu khoản": sorted(units - got),
                "điểm": f"{(points & dots).total()}/{points.total()}",
                "thừa điểm": [f"{u}{p}" for u, p in (dots - points).elements()],
                "thiếu điểm": [f"{u}{p}" for u, p in (points - dots).elements()],
            }
    text = json.dumps({"mã": _audit(), "kết quả": out}, ensure_ascii=False, indent=1)
    (HERE / "do_cau_truc.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
