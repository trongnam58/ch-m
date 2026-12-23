"""OblEx26 (Moore and Bandi, NLLP 2026) in the shape of a lawkg norm.

Obligations of anti-money-laundering texts, marked word by word by legal experts. Only the
published test file exists. Its documents are ordered by the hash of their name: even places are
for designing the checks, odd places stay locked until the checks are frozen.

The file has no licence, so it is read from a folder outside Git and never copied here.
"""

import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import NamedTuple

SHA256 = "50f116a2f671a8a5db3a42c96dddea6d420dac33980da4632b83af5a56f2f53c"
SOURCE = "https://github.com/pjm56/oblex26 (commit 0a3e8452, oblex26-test-data.zip)"
DESIGN, LOCKED = "design", "locked"


class Item(NamedTuple):
    document: str
    text: str  # the whole page
    norm: dict  # quote, bearer, modality, conditions; no events, the dataset marks none
    parties: tuple[str, ...]  # other parties named by the same obligation


def pages(path: Path) -> list[dict]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise SystemExit(f"{path} is not the published test file. Get it from {SOURCE}")
    return [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]


def halves(rows: list[dict]) -> dict[str, str]:
    """document -> half"""
    names = sorted({r["document_name"] for r in rows}, key=lambda n: hashlib.sha256(n.encode()).hexdigest())
    return {n: (DESIGN, LOCKED)[i % 2] for i, n in enumerate(names)}


def _spans(marks: Mapping[int, str], category: str, at: list[tuple[int, int]], text: str) -> list[str]:
    """Runs of neighbouring words with this category."""
    runs: list[list[int]] = []
    for i in sorted(i for i, c in marks.items() if c == category):
        if runs and i == runs[-1][1] + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return [text[at[a][0] : at[b][1]] for a, b in runs]


def modality(words: str, quote: str) -> str | None:
    """From the marked word of duty. None when the experts marked none."""
    said = words.lower()
    if not said:
        return None
    if re.search(r"\bnot\b|prohibit|unlawful", said) or re.match(r"no\b", quote.lower()):
        return "prohibition"
    return "right" if re.search(r"\bmay\b|entitled|permitted", said) else "obligation"


def _join(tokens: list[dict]) -> tuple[str, list[tuple[int, int]]]:
    """(text, place of each word). A word the PDF broke at a line end is made whole again."""
    text, at = "", []
    for i, t in enumerate(tokens):
        if text and not (
            text[-1] == "-" and tokens[i - 1]["text"][:-1].isalpha() and t["text"][:1].islower()
        ):
            text += " "
        elif text:
            text = text[:-1]
            at[-1] = (at[-1][0], len(text))
        at.append((len(text), len(text) + len(t["text"])))
        text += t["text"]
    return text, at


def items(rows: list[dict], half: str) -> Iterator[Item]:
    part = halves(rows)
    for page in rows:
        if part[page["document_name"]] != half:
            continue
        (text, at), marks = _join(page["tokens"]), {}
        for i, t in enumerate(page["tokens"]):
            for name, category in t["ob_category_map"].items():
                marks.setdefault(name, {})[i] = category
        for found in marks.values():
            quote = text[at[min(found)][0] : at[max(found)][1]]
            kind = modality(" ".join(_spans(found, "TYPE", at, text)), quote)
            if kind is None:
                continue
            norm = {
                "quote": quote,
                "bearer": " ".join(_spans(found, "HOLDER", at, text)).strip(" ,;.—"),
                "modality": kind,
                "conditions": _spans(found, "ANTECEDENT", at, text),
            }
            yield Item(page["document_name"], text, norm, tuple(_spans(found, "BENEFICIARY", at, text)))
