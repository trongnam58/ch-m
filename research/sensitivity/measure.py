"""Does a verdict turn on how the law is read, or on which records are missing?

python -m research.sensitivity.measure [--workers 3]

For each rule with an open question, on the 125 dev cases only:

reading   on the clean, whole log, some other reading turns "violated" into "not violated" or back
evidence  under the current reading, the plain SQL check no longer gives that answer on this view

The two are crossed, so a pair is moved by neither, by one or by both. Beside them stands what
v9.0 says on the same view. Description of dev, not a test: the system was designed on these cases.
"""

import argparse
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from openlaw import gates as learned
from openlaw import layer, questions
from openlaw.__main__ import RESULTS as LAYER
from openlaw.__main__ import _release
from openlaw.measure import SCOPE_OF, truths
from v90 import facts
from v90.base import facts as facts89
from v90.base import rights
from v90.base.evaluate import DRAWS, SCOPES, SEED
from v90.base.gate import CONCLUDED
from v90.base.kg import READ
from v90.base.report import share, table
from v90.core import sql as controls
from v90.core.cohort import fold
from v90.core.graph import ACT, TIME, key
from v90.core.sql import timestamp
from v90.judge import judge, mend
from v90.logic.assumptions import BINARY, UNK

OUT = LAYER.parent / "sensitivity"
SHARDS = 12
ONLINE, ACCEPTED = "O_Sent (online only)", "O_Accepted"
CELLS = ("neither", "reading", "evidence", "both")
SAID = ("right", "wrong", "silent")  # against the reading v9.0 assumes, which may be the open one
WORDS = {
    "neither": "Không đổi",
    "reading": "Chỉ do cách đọc luật",
    "evidence": "Chỉ do thiếu bằng chứng",
    "both": "Cả hai",
}
NAMES = {
    "clean": "Log sạch, thấy hết",
    "common": "Lỗi F1–F9",
    "extended": "Lỗi F10–F18",
    "rights": "Thiếu quyền",
    "rights_common": "Thiếu quyền + F1–F9",
    "rights_extended": "Thiếu quyền + F10–F18",
}


def moved(readings: Mapping[tuple, str]) -> bool:
    """Another reading changes whether the clean log breaks the rule."""
    return any(layer.broken(v) != layer.broken(readings[()]) for v in readings.values())


def cell(reading: bool, evidence: bool) -> str:
    return CELLS[reading + 2 * evidence]


def said_as(said: str, truth: str) -> str:
    """What v9.0 did with a pair whose clean verdict is `truth`."""
    if said == UNK:
        return "silent"
    return "right" if layer.broken(said) == layer.broken(truth) else "wrong"


def _said(world, gates, v, hidden: frozenset, codes: Sequence[str], known) -> dict[str, str]:
    g = fold(v.case) if len(gates) > 1 else 0
    found = judge(mend(v.rows, hidden, known), world.base.models[v.case][g])
    levels = {k: gates[g].level(found[k], v.access is not None) for k in codes}
    return {k: verdict if level == CONCLUDED else UNK for k, (level, verdict, _) in levels.items()}


def _pair_matters(rows: Sequence[Mapping]) -> bool:
    """The learned order is only used to place an event without a time."""
    acts = {r[ACT] for r in rows}
    return {ONLINE, ACCEPTED} <= acts and any(
        timestamp(r.get(TIME)) is None for r in rows if r[ACT] in (ONLINE, ACCEPTED)
    )


def _shard(job: tuple) -> dict[tuple[str, str, str], Counter]:
    """(case, scope, rule) -> counts."""
    gates, situation, shard = job
    world, book, out = facts.dev(), questions.load(), {}
    codes = sorted({c for q in book.values() for c in q.rules})
    base, vocabulary = world.base, world.base.policy.vocabulary | READ
    cases = sorted(base.clean if situation == "clean" else map(key, base.logs))[shard::SHARDS]
    truth = truths(world._replace(base=base._replace(clean={c: base.clean[c] for c in cases})), book)
    last = None
    for v in facts89.views(base, situation, cases):
        if last is not v.rows:
            last = v.rows
            hidden = rights.hidden(v.access, vocabulary) if v.access else frozenset()
            known = world.known[v.case][fold(v.case)]
            plain = controls.sql(v.rows, True) if v.rows else {}
            said = _said(world, gates, v, hidden, codes, known)
            other = None
            if (ONLINE, ACCEPTED) in known.order and _pair_matters(v.rows):
                less = known._replace(order=known.order - {(ONLINE, ACCEPTED)})
                other = _said(world, gates, v, hidden, codes, less)
        for code, readings in truth[v.case].items():
            real = readings[()]
            if real not in BINARY:
                continue
            reading = moved(readings)
            evidence = layer.broken(plain.get(code, UNK)) != layer.broken(real)
            count = out.setdefault((v.case, SCOPE_OF[v.family], code), Counter())
            count["pairs"] += v.weight
            count[cell(reading, evidence)] += v.weight
            count[f"{cell(reading, evidence)} {said_as(said[code], real)}"] += v.weight
            count["plain says nothing"] += v.weight * (layer.broken(plain.get(code, UNK)) is None)
            if other:
                count["placed by the order"] += v.weight
                count["changed without the order"] += v.weight * (other[code] != said[code])
    return out


def add(counts: Mapping[tuple, Counter], keep: int) -> dict:
    """Sum over everything but one part of the key (1 scope, 2 rule) and the scope."""
    out: dict = {}
    for name, c in counts.items():
        out.setdefault((name[1], name[2]) if keep == 2 else name[1], Counter()).update(c)
    return out


def intervals(counts: Mapping[tuple, Counter], scope: str) -> dict[str, list[float]]:
    """95% interval of each cell's share, cases drawn again."""
    cases = sorted({c for c, s, _ in counts if s == scope})
    names = ("pairs", *CELLS)
    x = np.zeros((len(cases), len(names)))
    for (c, s, _), n in counts.items():
        if s == scope:
            x[cases.index(c)] += [n[name] for name in names]
    drawn = (
        np.random.default_rng(SEED).multinomial(len(cases), np.full(len(cases), 1 / len(cases)), DRAWS) @ x
    )
    return {
        name: [float(q) for q in np.percentile(drawn[:, i] / drawn[:, 0], [2.5, 97.5])]
        for i, name in enumerate(names)
        if i
    }


def report(counts: Mapping[tuple, Counter]) -> str:
    by_scope, by_rule = add(counts, 1), add(counts, 2)
    rows, system, rules = [], [], []
    for s in SCOPES:
        c, ci = by_scope[s], intervals(counts, s)
        cells = [
            f"{share(c[n], c['pairs'])} [{100 * ci[n][0]:.1f}; {100 * ci[n][1]:.1f}]".replace(".", ",")
            for n in CELLS
        ]
        rows.append((NAMES[s], c["pairs"], *cells))
        for n in CELLS:
            if c[n]:
                system.append((NAMES[s], WORDS[n], *(share(c[f"{n} {x}"], c[n]) for x in SAID)))
    for (s, code), c in sorted(by_rule.items()):
        if s in ("clean", "common", "rights"):
            read, lost = c["reading"] + c["both"], c["evidence"] + c["both"]
            rules.append((code, NAMES[s], c["pairs"], share(read, c["pairs"]), share(lost, c["pairs"])))
    total = sum(counts.values(), Counter())
    order = (
        f"Thứ tự học được giữa {ONLINE} và {ACCEPTED}: có thể ảnh hưởng {total['placed by the order']} cặp, "
        f"bỏ nó đi thì đổi {total['changed without the order']} cặp. "
        f"SQL thường không trả lời ở {total['plain says nothing']} trên {total['pairs']} cặp."
    )
    return "\n\n".join(
        (
            table(
                (
                    "Tình huống",
                    "Cặp",
                    "Không đổi",
                    "Chỉ do cách đọc luật",
                    "Chỉ do thiếu bằng chứng",
                    "Cả hai",
                ),
                rows,
            ),
            table(("Tình huống", "Nhóm", "v9.0 trùng cách đọc đang dùng", "trái", "im"), system),
            table(("Quy tắc", "Tình huống", "Cặp", "Đổi do cách đọc", "Đổi do bằng chứng"), rules),
            order,
        )
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args(argv)
    gates = learned.folds(facts.dev(), _release(), LAYER / "gates.json", args.workers)
    jobs = [(gates, s, i) for s in ("noise", "clean") for i in range(SHARDS)]
    counts: dict[tuple, Counter] = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for part in pool.map(_shard, jobs):
            for k, c in part.items():
                counts.setdefault(k, Counter()).update(c)
    text = report(counts)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "KET-QUA.md").write_text(text + "\n", encoding="utf-8", newline="\n")
    saved = [[*k, dict(c)] for k, c in sorted(counts.items())]
    (OUT / "counts.json").write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
