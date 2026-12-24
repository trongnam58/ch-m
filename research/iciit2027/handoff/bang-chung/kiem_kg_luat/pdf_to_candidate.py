"""Read-only OJ 32008L0048 structural KG experiment. Not used by v10 or v90.

Input is the original PDF, not the project JSON. Reuse v10's text-only citation
tokenizer. Locations use page (1-based), block (0-based), and character offsets
in normalized provision text. A point node locates a marker, not the end of its
scope. Edges are proposals, never approved rules.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from v10 import references as ref

DOCUMENT = "32008L0048:EN:OJ"
SOURCE = "b32a643:datasets/directive_2008_48_EC.pdf"
EXPECTED = "ffbfc40c658f436c80fa6d4229bbb17f42817a33ae56e698db32082f0ec4ea9b"


def raw_pdf(path=None):
    data = (
        Path(path).read_bytes()
        if path
        else subprocess.check_output(["git", "show", SOURCE])
    )
    if hashlib.sha256(data).hexdigest() != EXPECTED:
        raise ValueError(
            "The adapter is only for the English OJ PDF of CELEX 32008L0048 at the pinned hash"
        )
    return data


def blocks(data):
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for page in pdf:
            for i, block in enumerate(page.get_text("dict", flags=0)["blocks"]):
                lines = block["lines"]
                text = "\n".join(
                    "".join(s["text"] for s in line["spans"]) for line in lines
                ).strip()
                if not text or ("Official Journal" in text and "L 133/" in text):
                    continue
                first = lines[0]["spans"][0]
                yield text, first["font"], first["size"], (page.number + 1, i)


def extract(data):
    sections = {}
    current = article = None
    for text, font, size, anchor in blocks(data):
        if m := re.fullmatch(r"ANNEX ([IVX]+)", text):
            current = "Annex" + m[1]
            sections[current] = {"header": anchor, "type": "Annex", "blocks": []}
            continue
        if current and current.startswith("Annex"):
            sections[current]["blocks"].append((text, anchor))
            continue
        if text.startswith(("Done at Strasbourg,", "CHAPTER ")):
            current = article = None
        if m := re.fullmatch(r"Article (\d+)", text):
            current = article = "Art" + m[1]
            if current in sections:
                raise ValueError(f"Duplicate {current}")
            sections[current] = {
                "header": anchor,
                "type": "Article",
                "blocks": [],
                "title": [],
            }
            continue
        if not current or size < 9:
            continue
        if font.endswith("Bold") and current == article:
            sections[article]["title"].append(text)
            continue
        if m := re.match(r"^(\d+)\.\s", text):
            current = f"{article}({m[1]})"
            if current in sections:
                raise ValueError(f"Duplicate {current}")
            sections[current] = {
                "header": anchor,
                "type": "Paragraph",
                "parent": article,
                "blocks": [],
            }
        sections[current]["blocks"].append((text, anchor))
    return sections


def plain(text):
    def join(m):
        return (
            m[1] + ("-" if m[1].lower() in {"pre", "out", "open", "non"} else "") + m[2]
        )

    return " ".join(re.sub(r"([A-Za-z]+)-\n([A-Za-z]+)", join, text).split())


LETTERS = r"\([a-z]\)(?:(?:, |,? and | or | to )\([a-z]\))*"
BEFORE = re.compile(rf"\bpoints? (?P<ls>{LETTERS}) of $")
AFTER = re.compile(
    rf"^(?:Articles?|[Pp]aragraphs?) (?:\d+[a-z]?(?:\(\d+\))?|\(\d+\))(?P<ls>{LETTERS})$"
)
SENTENCE = re.compile(r"\b(first|second) sentence of $")
ANNEX_POINT = re.compile(r"\bpoint \(([a-z])\) of Part ([IVX]+) of $")


def letters(words):
    out = []
    for m in re.finditer(r"\(([a-z])\)", words):
        if words[: m.start()].endswith(" to ") and out:
            if out[-1] >= m[1]:
                raise ValueError(f"Bad point range {words}")
            out += [chr(i) for i in range(ord(out[-1]) + 1, ord(m[1]) + 1)]
        else:
            out.append(m[1])
    return out


def structure(data):
    sections = extract(data)
    nodes, edges = {}, []
    for unit, q in sections.items():
        body = plain("\n".join(s for s, _ in q["blocks"]))
        nodes[unit] = {
            "type": q["type"],
            "title": plain("\n".join(q.get("title", []))),
            "header": q["header"],
            "text": body,
            "blocks": [b for _, b in q["blocks"]],
        }
        if "parent" in q:
            edges.append(
                {"type": "HAS_PARAGRAPH", "source": q["parent"], "target": unit}
            )
        annex = q["type"] == "Annex"
        if annex and unit != "AnnexI":
            continue  # Annexes II and III are forms, not legislative subparagraphs
        section = parent = unit
        expected, sub, pivot = "a", 0, 0
        for text, anchor in q["blocks"]:
            if annex and (part := re.match(r"^([IVX]+)\.\s", text)):
                section = parent = f"{unit}.Part{part[1]}"
                expected, sub = "a", 0
                nodes[section] = {"type": "AnnexPart", "unit": unit, "block": anchor}
                edges.append({"type": "HAS_PART", "source": unit, "target": section})
                continue
            m = re.match(r"^\(([a-z]+)\)\s", text)
            if not m:
                continue
            marker, first = "(" + m[1] + ")", plain(text)[:18]
            offset = body.index(first, pivot)
            pivot = offset + len(marker)
            if m[1] == expected:
                kind, source = "AnnexPoint" if annex else "Point", section
                expected, sub = chr(ord(expected) + 1), 0
                parent = section + marker
            elif parent != section and sub < 3 and m[1] == ("i", "ii", "iii")[sub]:
                kind, source = "AnnexSubpoint" if annex else "Subpoint", parent
                sub += 1
            else:
                raise ValueError(f"Ambiguous enumeration at {unit} {marker} {anchor}")
            name = source + marker
            if name in nodes:
                raise ValueError(f"Duplicate {name}")
            nodes[name] = {
                "type": kind,
                "marker": marker,
                "block": anchor,
                "start": offset,
                "unit": unit,
            }
            edges.append(
                {
                    "type": "HAS_" + kind.removeprefix("Annex").upper(),
                    "source": source,
                    "target": name,
                }
            )
    return nodes, edges


def enrich(nodes, edges):
    """Narrow cues that can be traced to a literal source. No operative effects."""
    for point, row in list(nodes.items()):
        if row["type"] != "Point":
            continue
        unit, offset = row["unit"], row["start"]
        snippet = nodes[unit]["text"][offset:]
        match = re.match(r"\([a-z]\) ‘([^’]+)’ means\b", snippet)
        if match:
            term = match[1]
            name = f"{point}:term"
            nodes[name] = {
                "type": "Term",
                "term": term,
                "unit": unit,
                "start": offset + match.start(1),
            }
            edges.append({"type": "DEFINES", "source": point, "target": name})

    # Delimit the listed items, independently from other references in the very same sentence.
    scope = re.compile(
        r"\bonly (?:the provisions of )?(?:Articles?|paragraphs?|that paragraph) [^.]*?shall apply\b"
    )
    for unit, row in list(nodes.items()):
        if row["type"] not in {"Paragraph", "Article"}:
            continue
        text = row["text"]
        for m in scope.finditer(text):
            start = (
                text.rfind(". ", 0, m.start()) + 2 if ". " in text[: m.start()] else 0
            )
            name = f"{unit}:only:{m.start()}"
            targets = [
                e
                for e in edges
                if e["source"] == unit
                and e["type"].startswith("CITES")
                and m.start() <= e["start"] < m.end()
            ]
            nodes[name] = {
                "type": "ScopeList",
                "unit": unit,
                "start": m.start(),
                "end": m.end(),
                "national_option_cue": "Member States may" in text[start : m.start()],
                "needs_resolution": not targets,
                "status": "review",
            }
            edges.append({"type": "HAS_SCOPE_LIST", "source": unit, "target": name})
            for e in targets:
                edges.append({"type": "LISTS", "source": name, "target": e["target"]})


def build(data):
    nodes, edges = structure(data)
    pending = []
    for unit, row in list(nodes.items()):
        text = row.get("text", "")
        citations = ref.citations(unit, text)
        counts = Counter((c.start, c.end) for c in citations)
        for c in citations:
            a, b = c.start, c.end
            prefix, raw = text[:a], text[a:b]
            one = counts[a, b] == 1
            before, after = BEFORE.search(prefix), AFTER.match(raw)
            sentence = SENTENCE.search(prefix)
            targets, kind = [c.target], "CITES"
            if c.act:
                # Keep the whole local surface for external references. No remote provision is imported.
                targets, kind = [f"external:{c.act}:{c.target}"], "CITES_EXTERNAL"
                nodes.setdefault(
                    targets[0],
                    {"type": "ExternalLocator", "act": c.act, "resolved": False},
                )
            elif c.target.startswith("Annex") and (part := ANNEX_POINT.search(prefix)):
                a = part.start()
                targets = [f"{c.target}.Part{part[2]}({part[1]})"]
                kind = "CITES_ANNEX_POINT"
            elif (before or after) and one:
                names = letters((before or after)["ls"])
                if before:
                    a = before.start()
                targets = [c.target + "(" + x + ")" for x in names]
                kind = "CITES_POINT"
            elif sentence and one:
                a = sentence.start()
                kind = "CITES_SENTENCE"
            elif c.part:
                pending.append([unit, c.start, "subdivision needs review"])
                continue
            for target in targets:
                if target not in nodes:
                    pending.append([unit, a, "unknown target " + target])
                    continue
                edge = {
                    "type": kind,
                    "source": unit,
                    "target": target,
                    "start": a,
                    "end": b,
                    "surface": text[a:b],
                }
                if kind == "CITES_SENTENCE":
                    edge["selector"] = sentence[1]
                if kind == "CITES_EXTERNAL":
                    edge["partial"] = c.part
                edges.append(edge)
        for m in re.finditer(r"\bpoint \(([a-z])\) of this subparagraph\b", text):
            target = unit + "(" + m[1] + ")"
            if target in nodes:
                edges.append(
                    {
                        "type": "CITES_POINT",
                        "source": unit,
                        "target": target,
                        "start": m.start(),
                        "end": m.end(),
                        "surface": m.group(),
                    }
                )
            else:
                pending.append([unit, m.start(), "local point needs review"])
    enrich(nodes, edges)
    pending.extend(
        [row["unit"], row["start"], "scope list has no resolved target"]
        for row in nodes.values()
        if row.get("needs_resolution")
    )
    return {
        "document": DOCUMENT,
        "sha256": EXPECTED,
        "status": "candidate",
        "nodes": nodes,
        "edges": edges,
        "unresolved": pending,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--pdf", help="Matching PDF, if historical Git objects are unavailable"
    )
    ap.add_argument(
        "--export", type=Path, help="New UTF-8 path for a local diagnostic graph"
    )
    args = ap.parse_args()
    g = build(raw_pdf(args.pdf))
    print(Counter(n["type"] for n in g["nodes"].values()))
    print(Counter(e["type"] for e in g["edges"]))
    print("Flagged for review (not a completeness estimate)", g["unresolved"])
    if args.export:
        with args.export.open("x", encoding="utf-8") as out:
            json.dump(g, out, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
