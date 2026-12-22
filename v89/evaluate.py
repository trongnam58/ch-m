"""Measure v8.9 on one cohort: coverage and risk, calibration, review queue, case studies.

A pair is a case and a scored rule. Coverage is the share of pairs with a satisfied or
violated reference that get a conclusion; risk is the share of those conclusions that is
wrong. Statement risk counts everything the system concludes on any pair, "does not
apply" included. The reference is the closed-world verdict on the clean, whole log: a
technical target, not a legal finding. On dev the release model is cross-fitted over
five case folds. Intervals resample cases.
"""

from collections import Counter
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.special import softmax

from v5.graph import key
from v88.assumptions import NO, OFF, YES
from v88.evaluate import fold

from . import facts, gate, protocol, service, study
from .gate import LABELS
from .live import reading

BENCH = {"common": range(1, 10), "extended": range(10, 19)}
SCOPES = {
    "clean": (facts.WHOLE,),
    **{s: tuple(("noise", f"F{i}") for i in r) for s, r in BENCH.items()},
    "rights": (facts.ROLE,),
    **{f"rights_{s}": tuple(("both", f"F{i}") for i in r) for s, r in BENCH.items()},
}
BUDGETS = (0.0025, 0.005, 0.01, 0.02)
OURS = {b: f"v89_{b * 100:g}%" for b in BUDGETS}
PRIMARY = OURS[gate.BUDGET]
# Two simple ways to respect rights: answer only when the viewer may see every type the
# rule reads (`rights`), and only when nothing the verdict needs is contradicted either.
BASELINES = ("sql", "rights", "rights_checked", "v88")
ARMS = (*BASELINES, *OURS.values())
COUNTS = (
    "pairs",
    "concluded",
    "wrong",
    "violations",
    "claimed",
    "claimed_right",
    "inactive_pairs",
    "spurious",  # satisfied or violated claimed where the rule does not apply
    "inactive_claimed",
    "inactive_wrong",
    "shown",  # violations concluded or named as likely, on every pair
    "shown_right",
)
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
# Published v8.8 numbers on the same grid. Another count means the inputs changed.
FROZEN = {
    ("common", "sql"): (106144, 71192, 5635),
    ("common", "v88"): (106144, 47941, 90),
}


def _table(job):
    return facts.table(*job)


def _learn(job):
    return gate.learn(*job)


def _study(job):
    world, release, cases = job
    out = {}
    for cid in cases:
        version = fold(cid) if len(world.models[cid]) > 1 else 0
        desk = service.Desk(world.policy, world.models[cid][version], release[version])
        out[cid] = study.case(world, desk, cid)
    return out


def tables(world: facts.World, pool: ProcessPoolExecutor, training: bool) -> facts.Table:
    jobs = [("noise", i, 3) for i in range(3)]
    jobs += [(s, 0, 1) for s in (facts.TRAINING if training else ())] + [("clean", 0, 1)]
    return facts.merge(list(pool.map(_table, [(world, *j) for j in jobs])))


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


def _limited(family: tuple) -> bool:
    return family == facts.ROLE or family[0] == "both"


class Scored:
    """Test rows of every version with the probabilities that apply to them."""

    def __init__(self, table: facts.Table, columns: Mapping, learned: list):
        x, verdict = gate.matrix(table.signatures, columns), facts.verdicts(table.signatures)
        rule = np.array([gate.SCORED.index(s[0]) for s in table.signatures])
        supported = np.array([s[2] for s in table.signatures])
        contradicted = np.array([bool(s[4]) for s in table.signatures])
        in_sight = np.array([s[8] for s in table.signatures])
        folds = np.array([fold(c) for c in table.cases])
        known = {f for s in SCOPES.values() for f in s}
        wanted = np.array([f in known for f in table.families])
        narrow = np.array([_limited(f) for f in table.families])
        parts = []
        for g, (v, fitted) in enumerate(zip(table.versions, learned, strict=True)):
            keep = wanted[v[:, 3]] & ((folds[v[:, 1]] == g) | (len(learned) == 1))
            s, case, y, family, w = v[keep].T
            p = softmax(x @ fitted.weights, axis=1)[s]
            said = verdict[s]
            mine = p[np.arange(len(s)), np.minimum(said, len(LABELS) - 1)]
            decided = said < len(LABELS)
            out = [decided, in_sight[s], in_sight[s] & ~contradicted[s], supported[s]]
            out = [o & decided for o in out]
            for b in BUDGETS:
                cuts = np.array(
                    [[fitted.cuts[b][gate.situation(q, v)] for v in LABELS] + [np.inf] for q in (False, True)]
                )
                out.append(mine >= cuts[narrow[family].astype(int), said])
            parts.append((rule[s], case, y, family, w, said, p, np.array(out).T))
        self.rule, self.case, self.y, self.family, self.w, self.said, self.p, self.out = (
            np.concatenate(z) for z in zip(*parts, strict=True)
        )
        self.cases, self.families = table.cases, table.families

    def rows(self, scope: str) -> np.ndarray:
        return np.isin(self.family, [self.families.index(f) for f in SCOPES[scope] if f in self.families])

    def counts(self) -> np.ndarray:
        """cases x families x arms x COUNTS"""
        shape = (len(self.cases), len(self.families))
        at = self.case * shape[1] + self.family
        inactive, no = LABELS.index(OFF), LABELS.index(NO)
        real, decides = self.y != inactive, self.said < inactive
        wrong = self.said != self.y
        likely = (self.p[:, no] >= gate.LEAN) & (self.p[:, no] >= self.p[:, LABELS.index(YES)])

        def total(mask):
            return np.bincount(at, self.w * mask, shape[0] * shape[1]).reshape(shape)

        out = []
        for arm, released in zip(ARMS, self.out.T, strict=True):
            r = released & decides
            shown = r & (self.said == no)
            if arm not in BASELINES:
                shown = shown | (~released & likely)
            off = released & (self.said == inactive)
            out.append(
                [
                    total(real),
                    total(r & real),
                    total(r & real & wrong),
                    total(self.y == no),
                    total(r & real & (self.said == no)),
                    total(r & real & (self.said == no) & ~wrong),
                    total(~real),
                    total(r & ~real),
                    total(off),
                    total(off & real),
                    total(shown),
                    total(shown & (self.y == no)),
                ]
            )
        return np.array(out).transpose(2, 3, 0, 1)


def _rate(a, b):
    return float(a / b) if b else None


def _summary(row):
    r = dict(zip(COUNTS, map(int, row), strict=True))
    return r | {k: _rate(sum(r[c] for c in a), sum(r[c] for c in b)) for k, (a, b) in RATES.items()}


def _interval(x):
    x = x[np.isfinite(x)]
    return [float(v) for v in np.percentile(x, [2.5, 97.5])] if len(x) else None


def intervals(per_case: np.ndarray) -> dict:
    """95% intervals for each arm and for its difference to every baseline."""
    per_case = per_case[per_case[:, 0, 0] > 0]  # cases this scope measured
    n = len(per_case)
    pick = np.random.default_rng(SEED).multinomial(n, np.full(n, 1 / n), DRAWS)
    total = np.einsum("dc,cak->kda", pick, per_case)
    s = dict(zip(COUNTS, total, strict=True))
    with np.errstate(invalid="ignore", divide="ignore"):
        value = {k: sum(s[c] for c in a) / sum(s[c] for c in b) for k, (a, b) in RATES.items()}
    out = {a: {k: _interval(v[:, i]) for k, v in value.items()} for i, a in enumerate(ARMS)}
    for i, a in enumerate(ARMS):
        for b in BASELINES:
            if a != b:
                j = ARMS.index(b)
                out[f"{a} - {b}"] = {k: _interval(v[:, i] - v[:, j]) for k, v in value.items()}
    return out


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


def group_rate(group: np.ndarray, hit: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Every row gets the hit rate of its own group, measured on these very rows.

    No order that only sees the group can put more hits first.
    """
    n, k = (np.bincount(group, z) for z in (w, w * hit))
    return (k / np.maximum(n, 1))[group]


def open_pairs(scored: Scored, scope: str) -> dict:
    """What the system still says about the pairs it does not conclude."""
    m = scored.rows(scope) & ~scored.out[:, ARMS.index(PRIMARY)]
    p, y, w = scored.p[m], scored.y[m], scored.w[m].astype(float)
    no, yes, off = LABELS.index(NO), LABELS.index(YES), LABELS.index(OFF)
    best = np.maximum(p[:, no], p[:, yes])
    lean = best >= gate.LEAN
    right = np.where(p[:, no] >= p[:, yes], no, yes) == y
    real = y != off
    simple = group_rate(scored.rule[m] * (len(LABELS) + 1) + scored.said[m], y == no, w)
    return {
        "open": int(w.sum()),
        "open_real": int(w[real].sum()),
        "leaning": int(w[lean].sum()),
        "leaning_right": int(w[lean & right].sum()),
        "leaning_stated": float((w * best)[lean].sum()),
        "leaning_real": int(w[lean & real].sum()),
        "violations": int(w[y == no].sum()),
        "queue": found_early(p[:, no], y == no, w),
        "queue_simple": found_early(simple, y == no, w),
        "calibration": calibration(p[:, no], y == no, w),
    }


def _add(parts: list[dict]) -> dict:
    out = {}
    for case in parts:
        for name, count in case.items():
            out.setdefault(name, Counter()).update(count)
    return {n: {"/".join(k) if isinstance(k, tuple) else k: v for k, v in c.items()} for n, c in out.items()}


def run(world: facts.World, workers: int, fitted: gate.Gate | None = None) -> tuple[dict, gate.Gate]:
    """(metrics, the release model for other cohorts). Without `fitted` it is learned here.

    Benchmark errors and case studies use the cases in `world.logs`, clean logs use all.
    """
    cases = sorted(map(key, world.logs))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        table = tables(world, pool, training=fitted is None)
        if fitted is None:
            columns, learned, final = train(table, pool)
        else:
            columns, final = fitted.columns, gate.Learned(fitted.weights, fitted.all_cuts)
            learned = [final]
        gates = [gate.Gate(columns, m.weights, m.cuts, gate.BUDGET) for m in learned]
        size = max(1, len(cases) // (6 * workers))
        chunks = [(world, gates, cases[i : i + size]) for i in range(0, len(cases), size)]
        studied = {c: r for part in pool.map(_study, chunks) for c, r in part.items()}
    scored = Scored(table, columns, learned)
    counts = scored.counts()

    def pick(scope):
        return counts[:, [i for i, f in enumerate(table.families) if f in SCOPES[scope]]].sum(1)

    metrics = {
        "audit": {
            "split": world.split,
            "cases": len(world.clean),
            "studied_cases": len(cases),
            "scored_rules": len(gate.SCORED),
            "distinct_findings": len(table.signatures),
            "features": len(columns),
            "people": len(world.policy.people),
            "roles": {
                r: {"people": sum(v == r for v in world.policy.people.values()), "sees": sorted(a)}
                for r, a in world.policy.roles.items()
            },
            "versions": len(learned),
        },
        "methods": {s: {a: _summary(pick(s)[:, i].sum(0)) for i, a in enumerate(ARMS)} for s in SCOPES},
        "families": {
            "/".join(f): {a: _summary(counts[:, i, j].sum(0)) for j, a in enumerate(ARMS)}
            for i, f in enumerate(table.families)
            if f[0] in ("noise", "both")
        },
        "intervals": {s: intervals(pick(s)) for s in SCOPES},
        "open": {s: open_pairs(scored, s) for s in SCOPES},
        "studies": _add(list(studied.values())),
        "reader": reading(),
    }
    metrics["preregistered"] = {"fixed": protocol.FIXED, "checks": protocol.judge(metrics)}
    return metrics, gate.Gate(columns, final.weights, final.cuts, gate.BUDGET)


def frozen_check(metrics: dict) -> dict:
    out = {}
    for (scope, arm), expected in FROZEN.items():
        r = metrics["methods"][scope][arm]
        got = (r["pairs"], r["concluded"], r["wrong"])
        if got != expected:
            raise ValueError(f"Published v8.8 numbers changed for {arm} on {scope}: {got}")
        out[f"{scope}/{arm}"] = list(got)
    return out
