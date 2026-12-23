"""Measure v9.0 beside v8.9 on exactly the same views.

Each arm says one thing about each pair of a view and a rule (SAYS). A histogram of what
was said against the reference gives every count and rate. Coverage and risk are defined as
in v8.9: conclusions on pairs whose reference is satisfied or violated, and the share of
those that is wrong. The reference is the closed-world verdict on the clean, whole log, or
a violation where one was planted: a technical target, not a legal finding.

`v90+bit` adds the breach answer where a role view does not conclude by itself. That arm is
right when it reports a breach exactly where the reference has one.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import NamedTuple

import numpy as np
from scipy.special import softmax

from . import facts, gate, leak, loss, plant, protocol
from .base import evaluate as evaluate89
from .base import facts as facts89
from .base import gate as gate89
from .base import study
from .base.gate import BUDGET, LABELS, LEAN, SCORED, situation
from .core.cohort import fold
from .core.graph import key
from .logic.assumptions import NO, OFF, YES
from .service import Desk

SAYS = SATISFIED, VIOLATED, INACTIVE, LEAN_YES, LEAN_NO, SILENT, BREACH, NO_BREACH = range(8)
BUDGETS = evaluate89.BUDGETS
OURS = {b: f"v90_{b * 100:g}%" for b in BUDGETS}
PRIMARY = OURS[BUDGET]
BIT = "v90+bit"
ARMS = ("sql", "v89", *OURS.values(), BIT)
BASELINES = ("sql", "v89", PRIMARY)
# "broken": the rules with a violation in the dev logs. The others were never tested by nature.
GROUPS = ("all", "broken")

SHOWS = ("recorded", "missing")  # does the whole log show how a planted rule was broken?
SCOPES = {
    **evaluate89.SCOPES,
    **{f"lost_{k}": (("lost", k),) for k in loss.KINDS},
    **{
        f"plant_{view}_{show}": tuple(
            ("plant", f"{view}|{how}|{code}")
            for how in plant.MECHANISMS
            if (how in plant.MISSING) == (show == "missing")
            for code in SCORED
        )
        for view in facts.PLANTED
        for show in SHOWS
    },
}


def _counts() -> dict:
    """count -> SAYS x LABELS table of 0 and 1"""
    say, y = np.meshgrid(SAYS, range(len(LABELS)), indexing="ij")
    yes, no, off = (y == LABELS.index(v) for v in (YES, NO, OFF))
    accuses = np.isin(say, (VIOLATED, BREACH))
    names = accuses | (say == LEAN_NO)
    leans = np.isin(say, (LEAN_YES, LEAN_NO))
    return {
        "pairs": ~off,
        "concluded": ~off & (accuses | np.isin(say, (SATISFIED, NO_BREACH))),
        "wrong": (yes & accuses) | (no & np.isin(say, (SATISFIED, NO_BREACH))),
        "violations": no,
        "claimed": ~off & accuses,
        "claimed_right": no & accuses,
        "inactive_pairs": off,
        "spurious": off & (accuses | (say == SATISFIED)),
        "inactive_claimed": (say == INACTIVE) | (off & (say == NO_BREACH)),
        "inactive_wrong": ~off & (say == INACTIVE),
        "shown": names,
        "shown_right": no & names,
        "missed": no & np.isin(say, (SATISFIED, INACTIVE, NO_BREACH)),
        "soothed": no & (say == LEAN_YES),
        "leaning": leans,
        "leaning_right": (yes & (say == LEAN_YES)) | (no & (say == LEAN_NO)),
    }


COUNTS = _counts()
RATES = {
    **evaluate89.RATES,
    "missed_rate": (("missed",), ("violations",)),
    "soothed_rate": (("soothed",), ("violations",)),
    "leaning_accuracy": (("leaning_right",), ("leaning",)),
}


def _table(job: tuple) -> facts89.Table:
    old, *rest = job
    return facts.table(*rest, old=old)


def _table89(job: tuple) -> facts89.Table:
    return facts89.table(*job)


def _learn(job: tuple) -> gate.Learned:
    *job, broken = job
    return gate.Learned(*gate.learn(*job), broken)


def tables(world: facts.World, pool: ProcessPoolExecutor, training: bool) -> tuple:
    """(v9.0 table, v8.9 table on the same views, v8.9 table on its own training views)"""
    measured = [("noise", i, 3) for i in range(3)] + [("clean", i, 2) for i in range(2)]
    extra = [("plant", i, 3) for i in range(3)] + [("lost", i, 3) for i in range(3)]
    learned = [(s, 0, 1) for s in (facts.TRAINING if training else ())]
    ours = pool.map(_table, [(False, world, *j) for j in (*measured, *extra, *learned)])
    old = pool.map(_table, [(True, world, *j) for j in (*measured, *extra)])
    # Three shards put the cases in the published order, which the bootstrap draws depend on.
    training89 = [(world.base, s, i, 3) for s in (*facts89.TRAINING, "clean") for i in range(3)]
    own = pool.map(_table89, training89 if training else [])
    return facts.merge(list(ours)), facts.merge(list(old)), facts89.merge(list(own)) if training else None


def _rules(signatures: list) -> np.ndarray:
    return np.array([SCORED.index(s[0]) for s in signatures])


def train(table: facts.Table, pool: ProcessPoolExecutor) -> tuple[dict, list, gate.Learned]:
    """(feature columns, one model per held-out fold, the model for other cohorts)"""
    use = [i for i, f in enumerate(table.families) if f in facts.NATURAL or f[0] == "plant"]
    folds, rule = np.array([fold(c) for c in table.cases]), _rules(table.signatures)
    versions = [v[np.isin(v[:, 3], use)] for v in table.versions]
    seen = {s for v in versions for s in np.unique(v[:, 0])}
    columns = gate.columns([table.signatures[s] for s in sorted(seen)])
    x, verdict = gate.matrix(table.signatures, columns), facts89.verdicts(table.signatures)
    calibrate, part = facts.calibration(table.families), facts89.parts(table.cases)

    def job(cells):
        broken = facts.broken(cells, rule, table.families)
        free = np.array([gate.allowed(s, broken) for s in table.signatures])
        mass = facts.masses(cells, rule, table.families)
        return x, verdict, free, cells, mass, part, calibrate, BUDGETS, broken

    held_out = [job(v[folds[v[:, 1]] != g]) for g, v in enumerate(versions)]
    # Each case with what was mined without its own fold, as a new case would be.
    every = job(np.vstack([v[folds[v[:, 1]] == g] for g, v in enumerate(versions)]))
    *crossed, final = pool.map(_learn, [*held_out, every])
    return columns, crossed, final


def spoken(p: np.ndarray, verdict: np.ndarray, cuts: Mapping, free: object = True, soothing: object = False):
    """[whole log, limited view] x signatures: what is said. `Gate.level`, for many at once."""
    yes, no = LABELS.index(YES), LABELS.index(NO)
    said = np.minimum(verdict, len(LABELS) - 1)
    mine, accuses = p[np.arange(len(p)), said], p[:, no] >= p[:, yes]
    lean = np.where(accuses, LEAN_NO, LEAN_YES)
    lean[(p[:, [yes, no]].max(1) < LEAN) | (~accuses & soothing)] = SILENT
    out = []
    for limited in (False, True):
        cut = np.array([cuts[situation(limited, v)] for v in LABELS])[said]
        out.append(np.where((verdict < len(LABELS)) & free & (mine >= cut), said, lean))
    return np.array(out)


class Rows(NamedTuple):
    """Measured cells. The two systems share cases and families, not rows."""

    rule: np.ndarray
    case: np.ndarray
    y: np.ndarray
    family: np.ndarray
    weight: np.ndarray
    says: np.ndarray  # rows x arms
    risk: np.ndarray  # stated probability of a violation


def _limited(family: tuple) -> bool:
    return family == facts.ROLE or family[0] == "both" or "role|" in family[1]


def _measured(table: facts.Table, learned: list) -> list:
    """The cells of each version that its own model never saw."""
    folds = np.array([fold(c) for c in table.cases])
    known = {f for s in SCOPES.values() for f in s}
    wanted = np.array([f in known for f in table.families])
    return [
        v[wanted[v[:, 3]] & ((folds[v[:, 1]] == g) | (len(learned) == 1))]
        for g, v in enumerate(table.versions)
    ]


def _joined(parts: list) -> Rows:
    return Rows(*(np.concatenate(z) for z in zip(*parts, strict=True)))


def score89(table: facts.Table, columns: Mapping, learned: list) -> Rows:
    x, verdict = gate89.matrix(table.signatures, columns), facts89.verdicts(table.signatures)
    rule, narrow = _rules(table.signatures), np.array([_limited(f) for f in table.families])
    parts = []
    for v, fitted in zip(_measured(table, learned), learned, strict=True):
        s, case, y, family, w = v[:, :5].T
        p = softmax(x @ fitted.weights, axis=1)
        says = spoken(p, verdict, fitted.cuts[BUDGET])[narrow[family].astype(int), s]
        parts.append((rule[s], case, y, family, w, says[:, None], p[s, LABELS.index(NO)]))
    return _joined(parts)


def score(table: facts.Table, columns: Mapping, learned: list) -> Rows:
    """Arms: sql, then v9.0 at every budget, then with the breach answer."""
    signatures = table.signatures
    x, verdict = gate.matrix(signatures, columns), facts89.verdicts(signatures)
    visible = np.array([LABELS.index(s[9]) if s[9] in LABELS else SILENT for s in signatures])
    soothing = np.array([gate.comforting(s) for s in signatures])
    rule, narrow = _rules(signatures), np.array([_limited(f) for f in table.families])
    parts = []
    for v, fitted in zip(_measured(table, learned), learned, strict=True):
        s, case, y, family, w, other = v.T
        p = softmax(x @ fitted.weights, axis=1)
        free = np.array([gate.allowed(q, fitted.broken) for q in signatures])
        at = narrow[family].astype(int)
        says = {b: spoken(p, verdict, fitted.cuts[b], free, soothing) for b in BUDGETS}
        own, checker = says[BUDGET][at, s], says[BUDGET][0, other]
        told = np.select([checker == VIOLATED, checker < LEAN_YES], [BREACH, NO_BREACH], own)
        bit = np.where((own >= LEAN_YES) & (other != facts.NOT_KEPT), told, own)
        arms = [visible[s], *(says[b][at, s] for b in BUDGETS), bit]
        parts.append((rule[s], case, y, family, w, np.array(arms).T, p[s, LABELS.index(NO)]))
    return _joined(parts)


def counted(rows: Rows, group: np.ndarray, at: np.ndarray, first: int, second: int) -> np.ndarray:
    """cases x scopes x groups x arms x COUNTS. `at`: family -> scope, or -1 to leave out."""
    shape = (first, second, len(SAYS), len(LABELS))
    scope, m = at[rows.family], np.array(list(COUNTS.values()), float)
    out = []
    for inside in (np.ones(len(group), bool), group):
        use = inside[rows.rule] & (scope >= 0)
        arms = []
        for says in rows.says.T:
            where = np.ravel_multi_index((rows.case[use], scope[use], says[use], rows.y[use]), shape)
            hist = np.bincount(where, rows.weight[use], np.prod(shape)).reshape(first, second, -1)
            arms.append(hist @ m.reshape(len(m), -1).T)
        out.append(arms)
    return np.array(out).transpose(2, 3, 0, 1, 4)


def _rate(a: float, b: float) -> float | None:
    return float(a / b) if b else None


def summary(row: np.ndarray) -> dict:
    r = dict(zip(COUNTS, map(int, row), strict=True))
    return r | {k: _rate(sum(r[c] for c in a), sum(r[c] for c in b)) for k, (a, b) in RATES.items()}


def _interval(x: np.ndarray) -> list | None:
    x = x[np.isfinite(x)]
    return [float(v) for v in np.percentile(x, [2.5, 97.5])] if len(x) else None


def intervals(per_case: np.ndarray) -> dict:
    """cases x arms x COUNTS -> 95% intervals of each arm and of its paired differences."""
    per_case = per_case[per_case.sum((1, 2)) > 0]
    n = len(per_case)
    if not n:
        return {}
    pick = np.random.default_rng(evaluate89.SEED).multinomial(n, np.full(n, 1 / n), evaluate89.DRAWS)
    s = dict(zip(COUNTS, np.einsum("dc,cak->kda", pick, per_case), strict=True))
    with np.errstate(invalid="ignore", divide="ignore"):
        value = {k: sum(s[c] for c in a) / sum(s[c] for c in b) for k, (a, b) in RATES.items()}
    out = {a: {k: _interval(v[:, i]) for k, v in value.items()} for i, a in enumerate(ARMS)}
    for i, a in enumerate(ARMS):
        for j, b in ((ARMS.index(b), b) for b in BASELINES if b != a):
            out[f"{a} - {b}"] = {k: _interval(v[:, i] - v[:, j]) for k, v in value.items()}
    return out


def queue(rows: Rows, families: list, scope: str) -> dict:
    """How well the pairs that are not concluded are ordered, most likely violation first."""
    v90 = rows.says.shape[1] > 1  # the v8.9 rows hold one arm
    primary = rows.says[:, 1 + BUDGETS.index(BUDGET) if v90 else 0]
    inside = [i for i, f in enumerate(families) if f in SCOPES[scope]]
    m = (primary >= LEAN_YES) & np.isin(rows.family, inside)
    hit, w = rows.y[m] == LABELS.index(NO), rows.weight[m].astype(float)
    return {
        "open": int(w.sum()),
        "violations": int(w[hit].sum()),
        "first": evaluate89.found_early(rows.risk[m], hit, w),
        "calibration": evaluate89.calibration(rows.risk[m], hit, w)["error"],
    }


def _study(job: tuple) -> dict:
    world, gates, cases, rules = job
    out = {}
    for cid in cases:
        version = fold(cid) if len(world.known[cid]) > 1 else 0
        desk = Desk(
            world.base.policy, world.base.models[cid][version], gates[version], world.known[cid][version]
        )
        heard = leak.listen(world.base.policy, desk, cid, world.base.clean[cid], rules)
        out[cid] = study.case(world.base, desk, cid), heard
    return out


def _by_family(ours: np.ndarray, families: list) -> dict:
    """The benchmark errors and the planted rules one by one, all rules together."""
    keep = [(i, f) for i, f in enumerate(families) if f[0] in ("noise", "both", "plant")]
    return {
        "/".join(f): {a: summary(ours[i, 0, j]) for j, a in enumerate(ARMS) if a in ("v89", PRIMARY, BIT)}
        for i, f in keep
    }


def _merged(ours: np.ndarray, old: np.ndarray) -> np.ndarray:
    """sql, v89, then the v9.0 arms. Both systems must have counted the same pairs."""
    names = list(COUNTS)
    same = [names.index(k) for k in ("pairs", "violations", "inactive_pairs")]
    if not np.array_equal(ours[..., :1, same], old[..., same]):
        raise ValueError("v8.9 and v9.0 did not judge the same views")
    return np.concatenate([ours[..., :1, :], old, ours[..., 1:, :]], axis=-2)


def _tallied(new: Rows, old: Rows, table: facts.Table, table89: facts.Table, group: np.ndarray) -> tuple:
    """(cases x SCOPES x groups x arms x COUNTS, families x groups x arms x COUNTS)"""
    n = len(table.cases)
    # Align the older table with this one.
    case = np.array([table.cases.index(c) for c in table89.cases])
    family = np.array([table.families.index(f) if f in table.families else -1 for f in table89.families])
    old = old._replace(case=case[old.case], family=family[old.family])
    where = {f: i for i, s in enumerate(SCOPES.values()) for f in s}
    scope = np.array([where.get(f, -1) for f in table.families])
    each = np.arange(len(table.families))
    per_case = [counted(r, group, scope, n, len(SCOPES)) for r in (new, old)]
    one = [r._replace(case=np.zeros_like(r.case)) for r in (new, old)]
    families = [counted(r, group, each, 1, len(each))[0] for r in one]
    return _merged(*per_case), _merged(*families)


def _described(world: facts.World, cases: Sequence[str], broken: frozenset, table: facts.Table) -> dict:
    policy = world.base.policy
    members = Counter(policy.people.values())
    return {
        "split": world.base.split,
        "cases": len(world.base.clean),
        "studied_cases": len(cases),
        "scored_rules": len(SCORED),
        "broken_rules": sorted(broken),
        "distinct_findings": len(table.signatures),
        "people": len(policy.people),
        "roles": {r: {"people": members[r], "sees": sorted(a)} for r, a in policy.roles.items()},
        "versions": len(table.versions),
    }


def run(
    world: facts.World, workers: int, fitted: gate.Gate | None = None, old: gate89.Gate | None = None
) -> tuple[dict, gate.Gate]:
    """(metrics, the release model for other cohorts).

    Without `fitted` and `old`, the released v9.0 and v8.9 models, both are learned here.
    """
    cases = sorted(map(key, world.base.logs))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        table, table89, training89 = tables(world, pool, training=fitted is None)
        if fitted is None:
            columns, learned, final = train(table, pool)
            columns89, learned89, _ = evaluate89.train(training89, pool)
        else:
            columns, final = fitted.columns, gate.Learned(fitted.weights, fitted.all_cuts, fitted.broken)
            columns89, learned89 = old.columns, [gate89.Learned(old.weights, old.all_cuts)]
            learned = [final]
        gates = [gate.Gate(columns, *m) for m in learned]
        size = max(1, len(cases) // (6 * workers))
        starts = range(0, len(cases), size)
        chunks = [(world, gates, cases[i : i + size], sorted(final.broken)) for i in starts]
        studied = [r for part in pool.map(_study, chunks) for r in part.values()]
    new, before = score(table, columns, learned), score89(table89, columns89, learned89)
    group = np.array([k in final.broken for k in SCORED])
    per_case, families = _tallied(new, before, table, table89, group)
    metrics = {
        "audit": _described(world, cases, final.broken, table) | {"features": len(columns)},
        "methods": {
            g: {
                s: {a: summary(per_case[:, i, k, j].sum(0)) for j, a in enumerate(ARMS)}
                for i, s in enumerate(SCOPES)
            }
            for k, g in enumerate(GROUPS)
        },
        "intervals": {
            g: {s: intervals(per_case[:, i, k]) for i, s in enumerate(SCOPES)} for k, g in enumerate(GROUPS)
        },
        "families": _by_family(families, table.families),
        "queue": {
            s: {"v90": queue(new, table.families, s), "v89": queue(before, table89.families, s)}
            for s in evaluate89.SCOPES
        },
        "studies": evaluate89._add([s for s, _ in studied]),
        "leak": leak.measure([h for _, part in studied for h in part], sorted(final.broken)),
    }
    metrics["preregistered"] = {"fixed": protocol.FIXED, "checks": protocol.judge(metrics)}
    return metrics, gate.Gate(columns, *final)


# Published dev numbers of v8.9: pairs, concluded, wrong. Others mean the inputs changed.
FROZEN = {
    "clean": (1708, 1697, 0),
    "rights": (10920, 5921, 0),
    "common": (106144, 63180, 302),
    "extended": (25723, 21158, 127),
    "rights_common": (106144, 36771, 144),
    "rights_extended": (25723, 12120, 46),
}


def frozen_check(metrics: Mapping) -> None:
    for scope, expected in FROZEN.items():
        r = metrics["methods"]["all"][scope]["v89"]
        got = (r["pairs"], r["concluded"], r["wrong"])
        if got != expected:
            raise ValueError(f"Published v8.9 numbers changed on {scope}: {got}")
