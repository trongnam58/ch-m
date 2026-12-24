"""How many drafts that turn the meaning around get past the checks. Offline.

python -X utf8 do_dot_bien.py DIR      from the root; DIR holds the laws read by `python -m v10 read`

The norms are those the sentence patterns find in each act, and the six clauses a model drafted earlier
when that draft is on this computer. The changes are made by a program, so the wrong answer is known.
"""

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT))
from lawkg import extract, mutants, propose, source, verify
from v10 import importing

LAWS = ("32008L0048.fmx4.zip", "32014L0017.xhtml", "32023L2225.fmx4.zip", "32011L0083.fmx4.zip")
SAVED = ROOT / "results" / "loan" / "lawkg" / "draft.json"


def patterns(folder: Path) -> dict:
    out = {}
    for file in LAWS:
        with source.using(importing.load(folder / file)):
            parties, texts = source.parties(), source.texts()
            made = [
                (f"{u}.N{i}", n, texts[u])
                for u in importing.clauses()
                for i, n in enumerate(propose.norms(u, texts[u], parties), 1)
            ]
            sound = [x for x in made if not x[1]["problems"]]
            out[file] = {"drafted": len(made), "refused as drafted": len(made) - len(sound)} | mutants.tally(
                sound, parties
            )
    return out


def saved() -> dict:
    drafted = extract.rechecked(json.loads(SAVED.read_text(encoding="utf-8"))["clauses"])
    held = [
        (n, x, source.clause(c).text)
        for c, d in drafted.items()
        for n, x in d["norms"].items()
        if not x["problems"]
    ]
    return {"the six clauses drafted by a model": mutants.tally(held, verify.BEARERS)}


if __name__ == "__main__":
    found = patterns(Path(sys.argv[1])) | (saved() if SAVED.is_file() else {})
    text = json.dumps(found, ensure_ascii=False, indent=1)
    (HERE / "do_dot_bien.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    total: dict[str, Counter] = {}
    for name, r in found.items():
        print(name, {k: r[k] for k in ("drafted", "refused as drafted", "norms") if k in r})
        for what, n in r["changes"].items():
            total.setdefault(what, Counter()).update(n)
    for what, n in sorted(total.items()):
        print(f"{what}: {dict(n)}")
