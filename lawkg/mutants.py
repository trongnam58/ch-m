"""Drafts made wrong on purpose, one field at a time, to see what the checks let through.

Each change turns a norm that passed into one that says something else than the law. A change is caught
when the checks refuse it, or put to the reviewer when it carries a doubt the right draft did not have.
Otherwise it is silent. A silent one still waits for a person, but nothing points at the mistake.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence

from . import capability, grounds, verify

REFUSED, FLAGGED, SILENT = "refused", "put to the reviewer", "silent"
FLIPS = {"obligation": ("prohibition", "right"), "prohibition": ("obligation", "right"), "right": ("obligation", "prohibition")}  # fmt: skip


def _limit(words: str) -> str | None:
    m = re.search(r"\d+", words)
    return words[: m.start()] + str(int(m[0]) + 1) + words[m.end() :] if m else None


def changes(norm: Mapping, parties: Sequence[str], other: Mapping) -> Iterator[tuple[str, dict]]:
    """(what was changed, the wrong norm). `other` is a sound norm of another clause."""
    for modality in FLIPS.get(norm["modality"], ()):
        yield f"modality to {modality}", {"modality": modality}
    for who in parties:
        if who not in (norm["bearer"], grounds.UNSTATED):
            yield "bearer to another party", {"bearer": who}
    if norm["bearer"] != grounds.UNSTATED:
        yield "bearer left out", {"bearer": grounds.UNSTATED}
    if norm["condition"]:
        yield "condition left out", {"condition": ""}
    if norm["limit"] and (wrong := _limit(norm["limit"])):
        yield "another number of days", {"limit": wrong}
    if norm["limit"]:
        yield "period left out", {"limit": ""}
    if norm["kind"] == capability.CONTENT:
        return
    if norm["earlier"] and norm["later"]:
        yield ("events in the wrong order", {"earlier": [norm["later"]], "later": norm["earlier"][0]})
        thing = " ".join(norm["earlier"][0].split()[-2:])
        yield "a thing in place of the act", {"earlier": [thing]}
    if other["later"]:
        yield "an event of another clause", {"later": other["later"]}


def judged(right: Mapping, wrong: Mapping, text: str, parties: Sequence[str]) -> str:
    if verify.problems(dict(wrong), text, parties):
        return REFUSED

    def doubts(n: Mapping) -> set[str]:
        return set(grounds.doubts(n, text, verify.limits(n["quote"], [n["condition"]])))

    return FLAGGED if doubts(wrong) - doubts(right) else SILENT


def tally(norms: Iterable[tuple[str, Mapping, str]], parties: Sequence[str]) -> dict:
    """`norms`: (name, a norm that passed, the text of its clause)"""
    held = list(norms)
    shaped = [n for _, n, _ in held if n["kind"] != capability.CONTENT]
    out: dict[str, Counter] = {}
    left: list[dict] = []
    for name, norm, text in held:
        other = next((n for n in shaped if n["quote"] != norm["quote"]), {"later": ""})
        for what, change in changes(norm, parties, other):
            said = judged(norm, dict(norm) | change, text, parties)
            row = f"{norm['kind'] if norm['kind'] == capability.CONTENT else 'order or period'}: {what}"
            out.setdefault(row, Counter())[said] += 1
            if said == SILENT:
                left.append(
                    {
                        "norm": name,
                        "change": what,
                        "to": next(iter(change.values())),
                        "quote": norm["quote"][:200],
                    }
                )
    return {"norms": len(held), "changes": {k: dict(v) for k, v in out.items()}, "silent": left}
