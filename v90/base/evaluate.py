"""Training of the v8.9 release model and the measures both systems share.

On dev the release model is cross-fitted over five case folds. Coverage, risk and the other
rates are defined here once; v90/evaluate.py counts and compares.
"""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ..core.cohort import fold
from . import facts, gate

BENCH = {"common": range(1, 10), "extended": range(10, 19)}
SCOPES = {
    "clean": (facts.WHOLE,),
    **{s: tuple(("noise", f"F{i}") for i in r) for s, r in BENCH.items()},
    "rights": (facts.ROLE,),
    **{f"rights_{s}": tuple(("both", f"F{i}") for i in r) for s, r in BENCH.items()},
}
BUDGETS = (0.0025, 0.005, 0.01, 0.02)
# rate -> (counts added up above the line, counts added up below it)
RATES = {
    "coverage": (("concluded",), ("pairs",)),
    "risk": (("wrong",), ("concluded",)),
    "statement_risk": (
        ("wrong", "spurious", "inactive_wrong"),
        ("concluded", "spurious", "inactive_claimed"),
    ),
    "recall": (("claimed_right",), ("violations",)),
    "precision": (("claimed_right",), ("claimed",)),
    "found": (("shown_right",), ("violations",)),
    "found_precision": (("shown_right",), ("shown",)),
}
SHARES = (0.1, 0.2, 0.3)
DRAWS = 2000
SEED = 890


def _learn(job):
    return gate.learn(*job)


def train(table: facts.Table, pool: ProcessPoolExecutor) -> tuple[dict, list, gate.Learned]:
    """(feature columns, one model per held-out fold, the model for other cohorts)."""
    columns = gate.columns(table.signatures)
    x, verdict = gate.matrix(table.signatures, columns), facts.verdicts(table.signatures)
    folds, plan = np.array([fold(c) for c in table.cases]), facts.plan(table.families)
    use = [f for f, name in enumerate(table.families) if name[0] in (*facts.TRAINING, "clean")]

    def job(cells):
        cells = cells[np.isin(cells[:, 3], use)]
        return x, verdict, cells, facts.parts(table.cases), plan, BUDGETS

    held_out = [job(v[folds[v[:, 1]] != g]) for g, v in enumerate(table.versions)]
    # Each case with invariants mined without its own fold, as a new case would be.
    every = job(np.vstack([v[folds[v[:, 1]] == g] for g, v in enumerate(table.versions)]))
    *crossed, final = pool.map(_learn, [*held_out, every])
    return columns, crossed, final


def _rate(a, b):
    return float(a / b) if b else None


def calibration(p: np.ndarray, hit: np.ndarray, w: np.ndarray) -> dict:
    """Ten bins of stated against observed frequency."""
    at = np.minimum((p * 10).astype(int), 9)
    n, said, seen = (np.bincount(at, z, 10) for z in (w, w * p, w * hit))
    bins = [
        {"pairs": int(a), "stated": float(b / a), "observed": float(c / a)}
        for a, b, c in zip(n, said, seen, strict=True)
        if a
    ]
    return {"bins": bins, "error": _rate(np.abs(said - seen).sum(), n.sum())}


def found_early(score: np.ndarray, hit: np.ndarray, w: np.ndarray) -> dict:
    """Share of the hits in the first 10, 20, 30% of a queue. Ties count pro rata."""
    level, at = np.unique(-score, return_inverse=True)
    n = np.r_[0, np.bincount(at, w, len(level)).cumsum()]
    k = np.r_[0, np.bincount(at, w * hit, len(level)).cumsum()]
    return {f"{q:.0%}": _rate(np.interp(q * n[-1], n, k), k[-1]) for q in SHARES}


def _add(parts: list[dict]) -> dict:
    out = {}
    for case in parts:
        for name, count in case.items():
            out.setdefault(name, Counter()).update(count)
    return {n: {"/".join(k) if isinstance(k, tuple) else k: v for k, v in c.items()} for n, c in out.items()}


