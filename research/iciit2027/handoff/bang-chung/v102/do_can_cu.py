"""Does the pack beside a provision hold what the provision leans on? Labels of a model, made blind.

python -X utf8 do_can_cu.py DIR      from the root of the repository; DIR holds the laws read by v10 read

For a labelled sentence, every provision of the same act it leans on is a ground of its unit, and a unit
that switches a provision off is a ground of that provision. A ground counts as found when all of its
points, or all of its words, are in the pack. Only sampled sentences have labels, so what else a pack holds
is given as characters and not as precision. The reader was corrected after samples 1 and 2 were seen, and
two cues were added after sample 3.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[4]))
sys.path.insert(0, str(HERE))
from cham_dan_chieu import LAWS, SAMPLES, load

from lawkg import bench, source
from lawkg.document import flat
from v10 import evidence, find, importing, references

GROUNDS = {"condition", "relies on", "definition", "without prejudice"}


def wanted(labels: dict, act: str) -> dict[str, set]:
    """unit -> {(unit of the ground, point or "")}"""
    out: dict[str, set] = {}
    for i, rows in labels.items():
        if not i.startswith(act + "#"):
            continue
        unit = i.split("#")[1].partition("@")[0]
        for c in rows:
            if c["act"] or c["target"] not in references.texts() or c["target"] == unit:
                continue
            if c["effect"] in GROUNDS:
                out.setdefault(unit, set()).update((c["target"], p) for p in c["points"] or [""])
            elif c["effect"] in bench.SWITCHES - {"applies only"} and references.texts()[c["target"]]:
                out.setdefault(c["target"], set()).add((unit, "sentence"))
    return out


def held(ground: tuple[str, str], pack: list) -> bool:
    unit, point = ground
    mine = [p for p in pack if p.unit == unit or references.article(p.unit) == unit]
    if point == "sentence":
        return bool(mine)
    known = evidence._spans().get(unit, {}).get(point)
    size = known or (0, len(flat(source.texts()[unit])))
    if not source.texts()[unit].strip():
        return {p.unit for p in mine} >= set(references.children(unit))
    return any(p.start <= size[0] and p.end >= size[1] for p in mine)


def main(folder: Path) -> None:
    out: dict = {}
    for budget in (1500, 3000, 6000):
        for labelled, _ in SAMPLES:
            labels = load(f"nhan/{labelled}")
            for act, file in LAWS.items():
                with source.using(importing.load(folder / file)):
                    need = wanted(labels, act)
                    for unit, grounds in need.items():
                        scores = find.scores(references.texts()[unit])
                        for way, spend in evidence.ways().items():
                            pack = spend(scores, [unit], budget)
                            row = (
                                out.setdefault(str(budget), {})
                                .setdefault(labelled, {})
                                .setdefault(
                                    way,
                                    {
                                        "provisions": 0,
                                        "grounds": 0,
                                        "found": 0,
                                        "all found": 0,
                                        "characters": 0,
                                    },
                                )
                            )
                            hits = sum(held(g, pack) for g in grounds)
                            row["provisions"] += 1
                            row["grounds"] += len(grounds)
                            row["found"] += hits
                            row["all found"] += hits == len(grounds)
                            row["characters"] += sum(p.end - p.start for p in pack)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    (HERE / "do_can_cu.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    for budget, samples in out.items():
        for name, rows in samples.items():
            for way, r in rows.items():
                print(f"{budget} {name} {way}: {r['found']}/{r['grounds']} grounds, {r['all found']}/{r['provisions']} "
                      f"provisions, {r['characters'] / r['provisions']:.0f} characters")  # fmt: skip


if __name__ == "__main__":
    main(Path(sys.argv[1]))
