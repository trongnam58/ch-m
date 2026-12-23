"""One batch scored by the frozen v9.0 code, and the batches added up."""

from collections.abc import Mapping, Sequence
from functools import lru_cache
from pathlib import Path

import numpy as np

from v90 import evaluate, facts, gate, output
from v90.base import evaluate as evaluate89
from v90.base import gate as gate89
from v90.base.gate import SCORED

from . import cohort

SITUATIONS = {"clean": ("clean", "lost"), "errors": ("noise", "plant")}
SCOPES = {
    "clean": tuple(s for s in evaluate.SCOPES if s in ("clean", "rights") or s.startswith("lost_")),
    "errors": tuple(
        s for s in evaluate.SCOPES if s.endswith(("common", "extended")) or s.startswith("plant_")
    ),
}
CHUNK = 50  # bootstrap draws held in memory at once


@lru_cache(maxsize=1)
def released() -> tuple[gate.Gate, gate89.Gate]:
    text = (output.RESULTS / "dev" / output.MODEL).read_text(encoding="utf-8")
    return gate.load(text), gate89.released()


def learned(g: gate.Gate) -> gate.Learned:
    return gate.Learned(g.weights, g.all_cuts, g.broken)


def batch(job: tuple[str, list, Path]) -> dict:
    """cases: cases x scopes x (all, broken) x arms x counts. rules: rules x scopes x arms x counts."""
    part, ids, path = job
    beside = cohort.companions(cohort.order(path), ids) if part == "errors" else ()
    world, (ours, old) = cohort.world(path, ids, beside), released()
    new, before = (
        facts.merge([facts.table(world, s, old=o) for s in SITUATIONS[part]]) for o in (False, True)
    )
    rows = evaluate.score(new, ours.columns, [learned(ours)])
    rows89 = evaluate.score89(before, old.columns, [gate89.Learned(old.weights, old.all_cuts)])
    at = [list(evaluate.SCOPES).index(s) for s in SCOPES[part]]

    def tally(inside: np.ndarray) -> np.ndarray:
        return evaluate._tallied(rows, rows89, new, before, inside)[0][:, at]

    one = np.eye(len(SCORED), dtype=bool)
    return {
        "cases": tally(np.array([k in ours.broken for k in SCORED])).astype(np.int32),
        "rules": np.array([tally(r)[:, :, 1].sum(0) for r in one]).astype(np.int64),
    }


def intervals(per_case: np.ndarray) -> dict:
    """`evaluate.intervals` with the same draws, a few at a time: 30,000 cases do not fit at once."""
    n_arms, n_counts = per_case.shape[1:]
    flat = per_case.reshape(len(per_case), -1)
    flat = flat[flat.sum(1) > 0].astype(float)
    n = len(flat)
    if not n:
        return {}
    rng, p = np.random.default_rng(evaluate89.SEED), np.full(n, 1 / n)
    sizes = [min(CHUNK, evaluate89.DRAWS - i) for i in range(0, evaluate89.DRAWS, CHUNK)]
    sums = np.vstack([rng.multinomial(n, p, k).astype(float) @ flat for k in sizes])
    s = dict(zip(evaluate.COUNTS, np.moveaxis(sums.reshape(-1, n_arms, n_counts), 2, 0), strict=True))
    with np.errstate(invalid="ignore", divide="ignore"):
        value = {k: sum(s[c] for c in a) / sum(s[c] for c in b) for k, (a, b) in evaluate.RATES.items()}
    column = {a: i for i, a in enumerate(evaluate.ARMS)}
    out = {a: {k: evaluate._interval(v[:, i]) for k, v in value.items()} for a, i in column.items()}
    for a, i in column.items():
        for b in evaluate.BASELINES:
            if a != b:
                j = column[b]
                out[f"{a} - {b}"] = {k: evaluate._interval(v[:, i] - v[:, j]) for k, v in value.items()}
    return out


def _by_rule(rules: np.ndarray, scopes: Sequence[str]) -> dict:
    return {
        code: {
            s: {a: evaluate.summary(rules[r, i, j]) for j, a in enumerate(evaluate.ARMS)}
            for i, s in enumerate(scopes)
        }
        for r, code in enumerate(SCORED)
    }


def metrics(part: str, parts: Sequence[Mapping], broken: frozenset) -> dict:
    """The shape of the v9.0 metrics, for the scopes of this part."""
    from . import protocol

    cases, scopes = np.concatenate([p["cases"] for p in parts]), SCOPES[part]
    groups = dict(enumerate(evaluate.GROUPS))
    out = {
        "audit": {"part": part, "cases": len(cases), "broken_rules": sorted(broken)},
        "methods": {
            g: {
                s: {a: evaluate.summary(cases[:, i, k, j].sum(0)) for j, a in enumerate(evaluate.ARMS)}
                for i, s in enumerate(scopes)
            }
            for k, g in groups.items()
        },
        "intervals": {
            g: {s: intervals(cases[:, i, k]) for i, s in enumerate(scopes)} for k, g in groups.items()
        },
        "rules": _by_rule(sum(p["rules"] for p in parts), scopes),
    }
    return out | {"checks": protocol.judge(part, out), "fixed": protocol.FIXED}
