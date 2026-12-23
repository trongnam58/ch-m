"""One probability model that decides whether to conclude, to lean or to stay open.

It reads the shape of a finding (rule, verdict, which kinds of fact are hidden, doubted
or open, which process invariants broke) and estimates how likely the verdict on the
true, whole log is satisfied, violated or inactive. A verdict is released when its
probability reaches a cut. The cut is the lowest one whose risk stays within the budget
in every calibration situation (upper 95% bound of a bootstrap over cases). Calibration
scores come from models that never saw the case.

This is a design rule, not a finite-sample guarantee. The released weights average the
models that gave the scores, the cut is the lowest passing one of many, and a bootstrap
shows no uncertainty where no error occurred. What the rule delivers is measured on other
errors and other cases.

Case content, identifiers and labels never enter. Rare signatures are shrunk by L2.
"""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

import numpy as np
from scipy import sparse
from scipy.optimize import minimize
from scipy.special import log_softmax, softmax

from ..core.graph import CODES
from ..logic.assumptions import BINARY, NO, OFF, UNK, YES, kind
from .judge import Finding

LABELS = (YES, NO, OFF)
# The frozen reference leaves R06 undecided: nothing to train on, so never concluded.
SCORED = tuple(k for k in CODES if k != "R06")
BUDGET = 0.005
WEIGHT = 3e4  # effective number of training pairs, sets how strongly L2 shrinks
DRAWS = 200
CONCLUDED, LEANING, OPEN = "CONCLUDED", "LEANING", "OPEN"
LEAN = 0.8
PARTS = 3  # calibration folds inside the training cases


def _kinds(atoms):
    return tuple(sorted(Counter(map(kind, atoms)).items()))


def signature(f: Finding) -> tuple:
    return (
        f.rule,
        f.verdict,
        f.supported,
        _kinds(f.hidden),
        _kinds(f.doubted),
        _kinds(f.open),
        f.clues,
        f.doubts,
        f.in_sight,
    )


def features(sig: tuple) -> dict:
    rule, verdict, supported, hidden, doubted, opened, clues, doubts, in_sight = sig
    out = {
        "one": 1.0,
        f"rule|{rule}|{verdict}": 1.0,
        f"supported|{supported}|{verdict}": 1.0,
        f"supported|{supported}|{rule}|{verdict}": 1.0,
        f"doubts|{verdict}": doubts / 4,
    }
    for name, kinds in (("hidden", hidden), ("doubted", doubted)):
        for k, n in kinds:
            out[f"{name}|{k}|{verdict}"] = n / 2
            out[f"{name}|{k}|{rule}|{verdict}"] = 1.0
    for k, n in opened:
        out[f"open|{k}|{verdict}"] = n / 2
    for i, n in enumerate(clues):
        if n:
            out[f"clue|{i}|{verdict}"] = float(n)
    return out


def matrix(signatures: Sequence[tuple], columns: Mapping) -> sparse.csr_matrix:
    data, row, col = [], [], []
    for i, s in enumerate(signatures):
        for name, x in features(s).items():
            j = columns.get(name)
            if j is not None:  # a feature never seen in training carries no weight
                data.append(x)
                row.append(i)
                col.append(j)
    return sparse.csr_matrix((data, (row, col)), (len(signatures), len(columns)))


def columns(signatures: Sequence[tuple]) -> dict:
    return {n: i for i, n in enumerate(sorted({n for s in signatures for n in features(s)}))}


def fit(x: sparse.csr_matrix, y: np.ndarray, w: np.ndarray, l2: float = 1.0) -> np.ndarray:
    """Multinomial logistic regression on (signature row, label, weight) counts."""
    n, d, k = x.shape[0], x.shape[1], len(LABELS)
    mass = np.zeros((n, k))
    np.add.at(mass, (np.arange(n), y), w)
    mass *= WEIGHT / mass.sum()
    total = mass.sum(1, keepdims=True)
    back = x.T.tocsr()

    def loss(flat):
        b = flat.reshape(d, k)
        z = x @ b
        grad = back @ (total * softmax(z, axis=1) - mass) + l2 * b
        return -(mass * log_softmax(z, axis=1)).sum() + l2 / 2 * (b**2).sum(), grad.ravel()

    found = minimize(loss, np.zeros(d * k), jac=True, method="L-BFGS-B", options={"maxiter": 300})
    return found.x.reshape(d, k)


def cut(score, wrong, w, case, budget: float, seed: int = 7) -> float:
    """The lowest score that keeps the upper 95% bound of the risk within the budget."""
    if not len(score):
        return float("inf")
    order = np.argsort(-score, kind="stable")
    score, wrong, w, case = score[order], wrong[order], w[order], case[order]
    # Equal scores are released together, so a threshold may only end a run of them.
    ends = np.flatnonzero(np.r_[score[1:] != score[:-1], True])
    ends = ends[np.unique(np.linspace(0, len(ends) - 1, 400).astype(int))]
    block = np.searchsorted(ends, np.arange(len(score)))
    ids, who = np.unique(case, return_inverse=True)
    n, bad = np.zeros((2, len(ids), len(ends)))
    np.add.at(n, (who, block), w)
    np.add.at(bad, (who, block), w * wrong)
    pick = np.random.default_rng(seed).multinomial(len(ids), np.full(len(ids), 1 / len(ids)), DRAWS)
    risk = (pick @ bad.cumsum(1)) / np.maximum(pick @ n.cumsum(1), 1e-9)
    good = np.flatnonzero(np.quantile(risk, 0.95, axis=0) <= budget)
    return float(score[ends[good[-1]]]) if len(good) else float("inf")


class Plan(NamedTuple):
    train: Sequence[int]  # families that fit the model, equal weight each
    calibrate: Mapping[str, Sequence[Sequence[int]]]  # viewer -> situations that must all hold


class Learned(NamedTuple):
    weights: np.ndarray
    cuts: dict  # budget -> {situation: cut}


def learn(
    x: sparse.csr_matrix,
    verdict: np.ndarray,  # per signature: index in LABELS, or len(LABELS) when undecided
    cells: np.ndarray,  # signature, case, label, family, weight
    part: np.ndarray,  # per case: calibration part
    plan: Plan,
    budgets: Sequence[float] = (BUDGET,),
) -> Learned:
    s, case, y, family, w = cells.T
    share = w / np.bincount(family, w).clip(1)[family]
    k = np.minimum(verdict, len(LABELS) - 1)

    def model(use):
        use = use & np.isin(family, plan.train)
        code, where = np.unique(s[use] * len(LABELS) + y[use], return_inverse=True)
        return fit(x[code // len(LABELS)], code % len(LABELS), np.bincount(where, share[use]))

    score, fitted = np.zeros(len(s)), []
    for j in range(PARTS):
        held = part[case] == j
        fitted.append(model(~held))
        p = softmax(x @ fitted[-1], axis=1)
        score[held] = p[s[held], k[s[held]]]
    cuts = {}
    for budget in budgets:
        cuts[budget] = {}
        for viewer, situations in plan.calibrate.items():
            for name, stated in (
                ("decides", verdict[s] < LABELS.index(OFF)),
                ("inactive", verdict[s] == LABELS.index(OFF)),
            ):
                picks = [stated & np.isin(family, f) for f in situations]
                cuts[budget][f"{viewer}|{name}"] = max(
                    cut(score[q], verdict[s[q]] != y[q], w[q].astype(float), case[q], budget) for q in picks
                )
    # The average of the models behind the scores, so new scores sit where the cuts were set.
    return Learned(np.mean(fitted, axis=0), cuts)


@dataclass(frozen=True, eq=False)
class Gate:
    columns: Mapping[str, int]
    weights: np.ndarray  # features x labels
    all_cuts: Mapping[float, Mapping[str, float]]  # budget -> situation -> cut
    budget: float

    @property
    def cuts(self) -> Mapping[str, float]:
        return self.all_cuts[self.budget]

    @cached_property
    def _memo(self) -> dict:
        return {}

    def probabilities(self, signatures: Sequence[tuple]) -> np.ndarray:
        return softmax(matrix(signatures, self.columns) @ self.weights, axis=1)

    def probability(self, f: Finding) -> dict:
        s = signature(f)
        if s not in self._memo:
            self._memo[s] = dict(zip(LABELS, map(float, self.probabilities([s])[0]), strict=True))
        return self._memo[s]

    def level(self, f: Finding, limited: bool) -> tuple[str, str, float | None]:
        """(level, statement, its probability). An unknown verdict is never concluded."""
        if f.rule not in SCORED:
            return OPEN, UNK, None
        p = self.probability(f)
        if f.verdict in p and p[f.verdict] >= self.cuts[situation(limited, f.verdict)]:
            return CONCLUDED, f.verdict, p[f.verdict]
        best = max(BINARY, key=lambda v: (p[v], v))
        return (LEANING, best, p[best]) if p[best] >= LEAN else (OPEN, UNK, None)

    def dump(self) -> dict:
        return {
            "columns": sorted(self.columns, key=self.columns.get),
            "weights": self.weights.tolist(),
            "cuts": [[b, {k: float(v) for k, v in c.items()}] for b, c in self.all_cuts.items()],
            "budget": self.budget,
        }


def situation(limited: bool, verdict: str) -> str:
    return f"{'limited' if limited else 'whole'}|{'inactive' if verdict == OFF else 'decides'}"


def released() -> Gate:
    """The published v8.9 model. A baseline for other cohorts has to be this one, not a relearned one."""
    return load(Path(__file__).with_name("release.json").read_text(encoding="utf-8"))


def load(data: str) -> Gate:
    d = json.loads(data)
    cuts = {float(b): c for b, c in d["cuts"]}
    return Gate({n: i for i, n in enumerate(d["columns"])}, np.array(d["weights"]), cuts, d["budget"])
