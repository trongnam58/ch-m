"""The v8.9 release rule, with three changes.

1. It also learns from events lost together and from planted violations (facts.py).
2. A rule nobody broke in the training logs is not called satisfied or inactive while the
   evidence is withheld. Such a verdict would only repeat "nobody ever did that".
3. "Leaning satisfied" is not said when evidence is withheld or when the visible log
   records a violation.

As in v8.9 the error budget is a design rule that is measured, not a guarantee.
"""

import json
from array import array
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import NamedTuple

import numpy as np
from scipy import sparse
from scipy.special import softmax

from .base import gate as gate89
from .base.gate import BUDGET, CONCLUDED, LABELS, LEAN, LEANING, OPEN, PARTS, SCORED, situation
from .judge import Finding, signature
from .logic.assumptions import BINARY, NO, OFF, UNK, YES


class Learned(NamedTuple):
    weights: np.ndarray
    cuts: dict  # budget -> {situation: cut}
    broken: frozenset  # rules with a violation in the training logs


def features(sig: tuple) -> dict:
    rule, verdict, visible, tags = sig[0], sig[1], sig[9], sig[10]
    out = gate89.features(sig[:9])
    out[f"visible|{visible}|{verdict}"] = 1.0
    out[f"visible|{rule}|{visible}|{verdict}"] = 1.0
    for t in tags:
        out[f"tag|{t}|{verdict}"] = 1.0
        out[f"tag|{t}|{rule}|{verdict}"] = 1.0
    return out


def columns(signatures: Sequence[tuple]) -> dict:
    return {n: i for i, n in enumerate(sorted({n for s in signatures for n in features(s)}))}


def matrix(signatures: Sequence[tuple], known: Mapping) -> sparse.csr_matrix:
    data, col, ends = array("d"), array("i"), array("i", [0])
    for s in signatures:
        for name, x in features(s).items():
            j = known.get(name)
            if j is not None:  # a feature never seen in training carries no weight
                data.append(x)
                col.append(j)
        ends.append(len(col))
    parts = (np.array(data), np.array(col, np.int32), np.array(ends, np.int32))
    return sparse.csr_matrix(parts, (len(signatures), len(known)))


def allowed(sig: tuple, broken: frozenset) -> bool:
    """May this verdict be concluded at all, however likely it is?"""
    return sig[0] in broken or sig[8].allows(sig[1])


def comforting(sig: tuple) -> bool:
    """Would "leaning satisfied" soothe where evidence is withheld or points the other way?"""
    return not sig[8].satisfied or NO in (sig[1], sig[9])


def learn(
    x: sparse.csr_matrix,
    verdict: np.ndarray,  # per signature: index in LABELS, or len(LABELS) when undecided
    free: np.ndarray,  # per signature: `allowed`
    cells: np.ndarray,  # signature, case, label, family, weight, ...
    mass: np.ndarray,  # per cell: weight in the fit; planted violations count only here
    part: np.ndarray,  # per case: calibration part
    calibrate: Mapping[str, Sequence[Sequence[int]]],
    budgets: Sequence[float],
) -> tuple[np.ndarray, dict]:
    """(weights, cuts). Same procedure as v8.9: scores come from models without the case."""
    s, case, y, family, w = cells[:, :5].T
    said = verdict[s]
    k = np.minimum(said, len(LABELS) - 1)
    score, fitted = np.zeros(len(s)), []
    for j in range(PARTS):
        held = part[case] == j
        use = ~held & (mass > 0)
        code, where = np.unique(s[use] * len(LABELS) + y[use], return_inverse=True)
        weight = np.bincount(where, mass[use])
        fitted.append(gate89.fit(x[code // len(LABELS)], code % len(LABELS), weight))
        p = softmax(x @ fitted[-1], axis=1)
        score[held] = p[s[held], k[held]]
    cuts = {b: {} for b in budgets}
    off = LABELS.index(OFF)
    for viewer, situations in calibrate.items():
        for name, stated in (("decides", said < off), ("inactive", said == off)):
            picks = [stated & free[s] & np.isin(family, f) for f in situations]
            for b in budgets:
                cuts[b][f"{viewer}|{name}"] = max(
                    gate89.cut(score[q], said[q] != y[q], w[q].astype(float), case[q], b) for q in picks
                )
    return np.mean(fitted, axis=0), cuts


@dataclass(frozen=True, eq=False)
class Gate:
    columns: Mapping[str, int]
    weights: np.ndarray  # features x labels
    all_cuts: Mapping[float, Mapping[str, float]]  # budget -> situation -> cut
    broken: frozenset
    budget: float = BUDGET

    @cached_property
    def _memo(self) -> dict:
        return {}

    def probability(self, f: Finding) -> dict:
        s = signature(f)
        if s not in self._memo:
            p = softmax(matrix([s], self.columns) @ self.weights, axis=1)[0]
            self._memo[s] = dict(zip(LABELS, map(float, p), strict=True))
        return self._memo[s]

    def level(self, f: Finding, limited: bool) -> tuple[str, str, float | None]:
        """(level, statement, its probability). An unknown verdict is never concluded."""
        if f.rule not in SCORED:
            return OPEN, UNK, None
        p, s = self.probability(f), signature(f)
        cuts = self.all_cuts[self.budget]
        sure = f.verdict in p and p[f.verdict] >= cuts[situation(limited, f.verdict)]
        if sure and allowed(s, self.broken):
            return CONCLUDED, f.verdict, p[f.verdict]
        best = max(BINARY, key=lambda v: (p[v], v))
        if p[best] < LEAN or (best == YES and comforting(s)):
            return OPEN, UNK, None
        return LEANING, best, p[best]

    def dump(self) -> dict:
        return {
            "columns": sorted(self.columns, key=self.columns.get),
            "weights": self.weights.tolist(),
            "cuts": [[b, {k: float(v) for k, v in c.items()}] for b, c in self.all_cuts.items()],
            "broken": sorted(self.broken),
            "budget": self.budget,
        }


def load(data: str) -> Gate:
    d = json.loads(data)
    return Gate(
        {n: i for i, n in enumerate(d["columns"])},
        np.array(d["weights"]),
        {float(b): c for b, c in d["cuts"]},
        frozenset(d["broken"]),
        d["budget"],
    )
