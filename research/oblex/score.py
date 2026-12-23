"""Do the checks of lawkg refuse what legal experts wrote, and do they notice planted faults?

python -m research.oblex.score PATH/test.jsonl [--half design|locked]

false alarm  a check refuses a norm exactly as the experts marked it
caught       a check that accepted the norm refuses it after one fault was planted in it

Only checks that read the wording can be measured. OblEx26 marks no order of events and no
period, so the checks on direction and time limit are not measured here.
"""

import argparse
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from lawkg import review, verify

from . import data
from .data import Item

FROZEN = "d5d43180dca200bf974877d211b303f63593f1fe56dc776997a0920f84515c20"  # lawkg/verify.py when the locked half was opened
CHECKS = ("condition", "bearer", "modality")
LISTED = "listed"  # shown to the reviewer, never refused
FAULTS = {
    "condition left out": "condition",
    "condition cut from the quote too": "condition",
    "another party of the sentence as bearer": "bearer",
    "duty turned into a right": "modality",
}


def refused(norm: Mapping, text: str, parties: Sequence[str]) -> set[str]:
    """Names of the checks that fire on this norm."""
    quote, found = norm["quote"], set()
    if verify.lost_condition(quote, norm["conditions"], text):
        found.add("condition")
    if verify.limits(quote, norm["conditions"]):
        found.add(LISTED)
    if norm["bearer"] and verify.wrong_bearer(norm["bearer"], quote, parties):
        found.add("bearer")
    if verify.wrong_modality(norm["modality"], quote):
        found.add("modality")
    return found


def planted(item: Item, parties: Sequence[str]) -> dict[str, dict]:
    """fault -> the norm with that fault, where it can be planted."""
    norm, out = item.norm, {}
    if norm["conditions"]:
        out["condition left out"] = norm | {"conditions": []}
        first = norm["conditions"][0]
        rest = norm["quote"].removeprefix(first).lstrip(" ,")
        if norm["quote"].startswith(first) and rest:
            out["condition cut from the quote too"] = norm | {"conditions": [], "quote": rest}
    who = norm["bearer"].lower()
    others = [
        p for p in parties if verify.names(p, norm["quote"]) and p.lower() not in who and who not in p.lower()
    ]
    if who and others:
        out["another party of the sentence as bearer"] = norm | {"bearer": others[0]}
    if norm["modality"] == "obligation":
        out["duty turned into a right"] = norm | {"modality": "right"}
    return out


def tally(items: Iterable[Item]) -> tuple[Counter, dict[str, Counter]]:
    """(counts over all norms, document -> counts)"""
    items = list(items)
    named: dict[str, dict] = {}
    for i in items:
        named.setdefault(i.document, {}).update(dict.fromkeys(p for p in (i.norm["bearer"], *i.parties) if p))
    total, by_document = Counter(), {}
    for item in items:
        parties = sorted(named[item.document])
        fired = refused(item.norm, item.text, parties)
        can_run = verify.names(item.norm["bearer"], item.norm["quote"]) if item.norm["bearer"] else False
        count = Counter(
            {"norms": 1, "bearer can run": can_run, "any": bool(fired - {LISTED}), **dict.fromkeys(fired, 1)}
        )
        for fault, norm in planted(item, parties).items():
            now = refused(norm, item.text, parties) - fired  # what already fired noticed nothing
            count[fault] = 1
            count[f"{fault}: caught"] = FAULTS[fault] in now
            count[f"{fault}: seen"] = bool(now & {FAULTS[fault], LISTED}) and FAULTS[fault] == "condition"
        total += count
        by_document[item.document] = by_document.get(item.document, Counter()) + count
    return total, by_document


def report(total: Counter, by_document: Mapping[str, Counter]) -> str:
    def share(a: int, b: int) -> str:
        return f"{a}/{b} ({a / b:.1%})" if b else "0/0"

    n = total["norms"]
    lines = ["| Expert norms | Refused by mistake |", "|---|---:|"]
    for c in (*CHECKS, "any", LISTED):
        lines.append(f"| {c} | {share(total[c], total['bearer can run'] if c == 'bearer' else n)} |")
    lines += ["", "| Planted fault | Caught | Caught or listed |", "|---|---:|---:|"]
    for f, check in FAULTS.items():
        seen = share(total[f"{f}: seen"], total[f]) if check == "condition" else "–"
        lines.append(f"| {f} | {share(total[f'{f}: caught'], total[f])} | {seen} |")
    lines += ["", "| Document | Norms | Refused by mistake |", "|---|---:|---:|"]
    lines += [
        f"| {d} | {c['norms']} | {share(c['any'], c['norms'])} |" for d, c in sorted(by_document.items())
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--half", choices=(data.DESIGN, data.LOCKED), default=data.DESIGN)
    args = parser.parse_args(argv)
    if args.half == data.LOCKED and review.text_sha(Path(verify.__file__)) != FROZEN:
        print("The checks were changed after this half was opened. These numbers are not a blind test.\n")
    print(report(*tally(data.items(data.pages(args.file), args.half))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
