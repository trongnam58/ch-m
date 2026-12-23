"""How far two readers agree, and how far the language model agrees with them.

python -m research.linking.score reader-1.json reader-2.json

Agreement with two people who are not lawyers says that a link fits the published description of
the process. It does not say that the link is right in law.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from research.expert.score import distinct, kappa
from v90.base.report import share, table

from .form import NOTHING, OUT, page

DRAWS, SEED = 2000, 20261223
MODELS = {"names": "LLM, chỉ thấy tên hoạt động", "described": "LLM, thấy cả lời giải thích"}


def check(data: object, source: str) -> dict[str, frozenset]:
    """event -> chosen activities, empty for "no activity". Refuses an unfinished or foreign form."""
    form = page()
    if not isinstance(data, dict) or data.get("form") != form["form"]:
        raise SystemExit(f"{source}: không phải câu trả lời của phiếu {form['form']}.")
    given, allowed = data.get("answers"), {NOTHING, *form["activities"]}
    names = [e["id"] for e in form["events"]]
    if not isinstance(given, dict) or not given.keys() <= set(names):
        raise SystemExit(f"{source}: có câu không thuộc phiếu.")
    for name in names:
        chosen = given.get(name)
        if not isinstance(chosen, list) or not chosen or not all(isinstance(c, str) for c in chosen):
            raise SystemExit(f"{source}: sự kiện {name} chưa trả lời.")
        if not set(chosen) <= allowed or (NOTHING in chosen and len(chosen) > 1):
            raise SystemExit(f"{source}: sự kiện {name} có lựa chọn lạ.")
    return {n: frozenset(given[n]) - {NOTHING} for n in sorted(names)}


def load(path: Path) -> dict[str, frozenset]:
    try:
        return check(json.loads(path.read_text(encoding="utf-8-sig")), path.name)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{path.name}: không đọc được ({type(error).__name__}).") from error


def _cells(a: Mapping, events: Sequence[str]) -> list[bool]:
    return [act in a[e] for e in events for act in page()["activities"]]


def compare(a: Mapping[str, frozenset], b: Mapping[str, frozenset]) -> dict:
    """Kappa on "is there any trace" and on every event-activity cell, with events drawn again."""
    events = sorted(a)
    rng, drawn = np.random.default_rng(SEED), []
    for _ in range(DRAWS):
        pick = [events[i] for i in rng.integers(len(events), size=len(events))]
        k = kappa([bool(a[e]) for e in pick], [bool(b[e]) for e in pick])
        if k is not None:
            drawn.append(k)
    return {
        "events": len(events),
        "same": sum(a[e] == b[e] for e in events),
        "trace": kappa([bool(a[e]) for e in events], [bool(b[e]) for e in events]),
        "interval": [float(q) for q in np.percentile(drawn, [2.5, 97.5])] if drawn else None,
        "cells": kappa(_cells(a, events), _cells(b, events)),
    }


def _num(x: float | None) -> str:
    return "–" if x is None else f"{x:.2f}".replace(".", ",")


def _row(name: str, c: Mapping) -> tuple:
    span = "" if c["interval"] is None else f" [{_num(c['interval'][0])}; {_num(c['interval'][1])}]"
    return name, share(c["same"], c["events"]), _num(c["trace"]) + span, _num(c["cells"])


def report(readers: Sequence[Mapping], models: Mapping[str, Mapping]) -> str:
    one, two = readers
    rows = [_row("Hai người với nhau", compare(one, two))]
    for name, said in models.items():
        rows += [_row(f"{MODELS[name]}, với người {i}", compare(said, r)) for i, r in enumerate(readers, 1)]
    agreed = {e: one[e] for e in one if one[e] == two[e]}
    both = (
        f"Hai người trùng nhau ở {len(agreed)}/{len(one)} sự kiện, trong đó "
        f"{sum(not v for v in agreed.values())} sự kiện cả hai nói không có dấu vết."
    )
    lines = [
        "# Nối sự kiện trong luật với hoạt động trong nhật ký",
        table(("So", "Trùng hoàn toàn", "Kappa có hay không có dấu vết [95%]", "Kappa từng ô"), rows),
        both,
    ]
    for name, said in models.items():
        same = sum(said[e] == v for e, v in agreed.items())
        lines.append(
            f"{MODELS[name]}: trùng {share(same, len(agreed))} trên các sự kiện hai người đã thống nhất."
        )
    words = {e["id"]: e for e in page()["events"]}
    differ = [
        (e, words[e]["clause"], words[e]["vi"], *(", ".join(sorted(r[e])) or "không có" for r in readers))
        for e in sorted(one)
        if one[e] != two[e]
    ]
    lines.append(table(("Sự kiện", "Khoản", "Nội dung", "Người 1", "Người 2"), differ) if differ else "")
    return "\n\n".join(filter(None, lines)) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("readers", type=Path, nargs=2)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    models = {n: load(p) for n in MODELS if (p := args.out / f"llm-{n}.json").is_file()}
    readers = [load(p) for p in args.readers]
    distinct(readers)
    for path, said in zip(args.readers, readers, strict=True):
        if said in models.values():
            raise SystemExit(f"{path.name}: đây là câu trả lời của mô hình, không phải của người.")
    text = report(readers, models)
    (args.out / "KET-QUA.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
