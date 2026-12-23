"""Plain SQL that learned when to stay silent, next to v9.0. Offline, dev cases only.

python -m research.abstaining_sql.measure

Added after all results were known, to ask how much of v9.0 is mere abstention. The baseline is
trained, calibrated and cross-fitted exactly like v9.0. It sees only the rule, the SQL verdict on
the visible part, and whether what the rule reads is in sight. It repairs nothing and knows no sign
of damage. A second baseline learns nothing: it repeats the SQL verdict when everything the rule reads
is in sight and is silent otherwise. The first run rebuilds the dev tables (about 10 minutes, 3 workers) and keeps them.
"""

import pickle
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np
from scipy import sparse
from scipy.special import softmax

from v90 import evaluate, facts, gate, output
from v90.base import facts as facts89
from v90.base.gate import LABELS, SCORED
from v90.core.cohort import fold

KEPT = output.ROOT / "results/loan/abstaining_sql/tables.pkl"
WORKERS = 3
SCOPES = ("clean", "rights", "common", "extended", "rights_common", "rights_extended")
VERDICT, IN_SIGHT = 9, 8  # fields of a signature


class Tables(NamedTuple):
    digest: str
    table: facts.Table
    columns: dict
    folds: list  # one trained model for each held-out fold
    final: gate.Learned


def tables(path: Path = KEPT) -> Tables:
    """What the frozen code learns on dev. A file made by other code is not used."""
    digest = output.code_digest()
    if path.is_file():
        kept = pickle.loads(path.read_bytes())  # written below, never downloaded
        if kept[0] == digest:
            return Tables(*kept)
    world = facts.dev()
    with ProcessPoolExecutor(WORKERS) as pool:
        table, _, _ = evaluate.tables(world, pool, True)
        made = Tables(digest, table, *evaluate.train(table, pool))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(tuple(made)))
    return made


def features(signature: Sequence) -> dict[str, float]:
    rule, said, seen = signature[0], signature[VERDICT], signature[IN_SIGHT]
    names = (
        f"{rule}|{said}",
        f"said|{said}",
        f"{rule}|{said}|{seen.satisfied}|{seen.inactive}",
        f"{said}|{seen.satisfied}",
    )
    return dict.fromkeys(names, 1.0)


def matrix(signatures: Sequence) -> sparse.csr_matrix:
    rows = [features(s) for s in signatures]
    column = {n: i for i, n in enumerate(sorted({n for r in rows for n in r}))}
    at = ([i for i, r in enumerate(rows) for _ in r], [column[n] for r in rows for n in r])
    return sparse.csr_matrix(([v for r in rows for v in r.values()], at), (len(rows), len(column)))


def abstaining(t: facts.Table, folds: list, budget: float = evaluate.BUDGET) -> np.ndarray:
    """What the baseline says on the cells that `evaluate.score` measures, in the same order."""
    signatures, x = t.signatures, matrix(t.signatures)
    said = np.array([LABELS.index(s[VERDICT]) if s[VERDICT] in LABELS else len(LABELS) for s in signatures])
    use = [i for i, f in enumerate(t.families) if f in facts.NATURAL or f[0] == "plant"]
    of_case, rule = np.array([fold(c) for c in t.cases]), evaluate._rules(signatures)
    part, calibrate = facts89.parts(t.cases), facts.calibration(t.families)
    narrow = np.array([evaluate._limited(f) for f in t.families]).astype(int)
    out = []
    for g, (version, measured) in enumerate(zip(t.versions, evaluate._measured(t, folds), strict=True)):
        cells = version[np.isin(version[:, 3], use)]
        cells = cells[of_case[cells[:, 1]] != g]
        broken = facts.broken(cells, rule, t.families)
        free = np.array([s[0] in broken or s[IN_SIGHT].allows(s[VERDICT]) for s in signatures])
        mass = facts.masses(cells, rule, t.families)
        weights, cuts = gate.learn(x, said, free, cells, mass, part, calibrate, evaluate.BUDGETS)
        says = evaluate.spoken(softmax(x @ weights, axis=1), said, cuts[budget], free)
        out.append(says[narrow[measured[:, 3]], measured[:, 0]])
    return np.concatenate(out)


def in_sight(t: facts.Table, folds: list, sql: np.ndarray) -> np.ndarray:
    """The SQL verdict where everything the rule reads is in sight, else silence. Nothing is learned."""
    whole = np.array([s[IN_SIGHT].satisfied for s in t.signatures])
    cells = np.concatenate(evaluate._measured(t, folds))[:, 0]
    return np.where(whole[cells], sql, evaluate.SILENT)


def cell(rows: evaluate.Rows, says: np.ndarray, families: Sequence, rules: set, scope: str) -> dict:
    inside = np.array([k in rules for k in SCORED])[rows.rule]
    here = inside & np.isin(rows.family, [i for i, f in enumerate(families) if f in evaluate.SCOPES[scope]])
    counts = np.zeros((len(evaluate.COUNTS[next(iter(evaluate.COUNTS))]), len(LABELS)))
    np.add.at(counts, (says[here], rows.y[here]), rows.weight[here])
    return {k: float((counts * m).sum()) for k, m in evaluate.COUNTS.items()}


def groups(broken: frozenset) -> dict[str, set]:
    """R05 and R09 have the same label in all 125 cases, so one of them is counted."""
    once = set(broken) - {"R09"}
    return {
        "eight rules": set(broken),
        "R05 and R09 once": once,
        "R05 and R09 once, no R12": once - {"R12"},
        "R07 and R17": {"R07", "R17"},
    }


def markdown(found: Mapping[tuple, Mapping]) -> str:
    def shown(c: Mapping) -> str:
        wrong = c["wrong"] / c["concluded"] if c["concluded"] else 0
        return f"{c['concluded'] / c['pairs']:.1%} / {wrong:.2%} / {c['missed']:.0f}"

    lines = ["Coverage / wrong among conclusions / violations called satisfied or inactive.", ""]
    lines += ["| Rules | Method | " + " | ".join(SCOPES) + " |", "|---" * (len(SCOPES) + 2) + "|"]
    for group, method in dict.fromkeys((g, m) for g, m, _ in found):
        cells = " | ".join(shown(found[group, method, s]) for s in SCOPES)
        lines.append(f"| {group} | {method} | {cells} |")
    return "\n".join(lines)


def main() -> int:
    t = tables()
    rows = evaluate.score(t.table, t.columns, t.folds)
    ours = rows.says[:, 1 + evaluate.BUDGETS.index(evaluate.BUDGET)]
    sql = rows.says[:, 0]
    methods = {
        "SQL": sql,
        "SQL in full sight": in_sight(t.table, t.folds, sql),
        "SQL that abstains": abstaining(t.table, t.folds),
        "v9.0": ours,
    }
    print(
        markdown(
            {
                (group, method, scope): cell(rows, says, t.table.families, rules, scope)
                for group, rules in groups(t.final.broken).items()
                for method, says in methods.items()
                for scope in SCOPES
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
