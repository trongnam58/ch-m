"""What the breach answer tells a person beyond what they already see.

An attacker who knows the policy, sees one role view and has studied other cases predicts
(a) the message itself and (b) whether an event of a withheld type happened. The messages
are worth as many bits as the attacker needs, on average, to be told what they could not
predict. Rules are taken one after the other, each with the earlier messages known, so two
rules that say the same are not counted twice. This attacker is one simple model: a better
one would need fewer bits and could gain more. The numbers describe; they bound nothing.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from random import Random
from typing import NamedTuple

import numpy as np
from scipy import sparse
from scipy.special import softmax

from . import breach
from .base import facts as facts89
from .base import gate as gate89
from .base import noise, rights
from .base.gate import CONCLUDED
from .core.cohort import fold
from .core.graph import ACT, DAY, LIFE
from .repair import when
from .service import Desk

MODES = {"three messages": lambda said: said, "quiet": breach.hushed}
COPIES = 4  # damaged logs per case, each seen by one person
L2, FLOOR, DRAWS, FEWEST = 3.0, 1e-3, 1000, 20
SPANS = (1, 7, 14, 30)


class Heard(NamedTuple):
    case: str
    log: str  # clean or damaged
    role: str
    known: Mapping  # what the person knows without the messages
    said: Mapping  # rule -> message, only where their own check does not conclude
    happened: Mapping  # withheld type -> did it complete in this case


def _known(sight, view: Sequence[Mapping]) -> dict:
    done = Counter(r[ACT] for r in view if str(r.get(LIFE) or "").lower() == "complete")
    times = [t for r in view if (t := when(r)) is not None]
    days = (max(times) - min(times)) / DAY if times else 0
    last = max((r for r in view if when(r) is not None), key=when, default=None)
    names = {f"has|{a}" for a in done} | {f"many|{a}" for a, n in done.items() if n > 1}
    names |= {f"longer|{d}" for d in SPANS if days > d}
    names |= {f"own|{k}|{level}|{v}" for k, (level, v, _) in sight.levels.items()}
    names.add(f"type|{view[0].get('case:ApplicationType')}")
    if last is not None:
        names.add(f"last|{last[ACT]}")
    role = sight.access.role
    out = {"one": 1.0, f"role|{role}": 1.0, "events": np.log1p(len(view)) / 3}
    return out | dict.fromkeys((x for n in sorted(names) for x in (n, f"{role}&{n}")), 1.0)


def _heard(
    desk: Desk, case: str, log: str, rows: list, person: str, rules: Sequence[str], truth: set
) -> Heard:
    access, view = facts89.limited(rows, person, desk.policy)
    sight, end = desk.look(rows, access), breach.due(view)
    answers = desk.checker(rows, end) if end is not None else {}
    said = {k: answers[k] for k in rules if answers and sight.levels[k][0] != CONCLUDED}
    happened = {a: a in truth for a in sorted(sight.withheld & desk.policy.vocabulary)}
    return Heard(case, log, access.role, _known(sight, view), said, happened)


def listen(policy: rights.Policy, desk: Desk, case: str, rows: list, rules: Sequence[str]) -> list[Heard]:
    """Everyone on the clean log, and one person on each damaged copy."""
    truth = {r[ACT] for r in rows if str(r.get(LIFE) or "").lower() == "complete"}
    out = [_heard(desk, case, "clean", rows, p, rules, truth) for p in facts89.team(rows, policy)]
    for i in range(COPIES):
        rng = Random(f"leak/{case}/{i}")
        bad = noise.corrupt(rows, rng)
        if people := facts89.team(bad, policy):
            out.append(_heard(desk, case, "damaged", bad, rng.choice(people), rules, truth))
    return out


def _design(known: Sequence[Mapping]) -> sparse.csr_matrix:
    names, row, col, data = {}, [], [], []
    for i, f in enumerate(known):
        for name, x in f.items():
            row.append(i)
            col.append(names.setdefault(name, len(names)))
            data.append(x)
    return sparse.csr_matrix((data, (row, col)), (len(known), len(names)))


def _guess(known: Sequence[Mapping], y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    """Probability of each label, from other case folds."""
    x, p = _design(known), np.full((len(y), 3), 1 / 3)
    for g in np.unique(folds):
        rest = folds != g
        if rest.any():
            w = np.full(rest.sum(), 1.0)
            fitted = gate89.fit(x[rest], y[rest], w, L2 * gate89.WEIGHT / rest.sum())
            p[~rest] = softmax(x[~rest] @ fitted, axis=1)
    p = np.clip(p, FLOOR, 1)
    return p / p.sum(1, keepdims=True)


def _with(heard: Sequence[Heard], rules: Sequence[str], hush) -> list[dict]:
    """What the person knows after the messages about `rules`."""
    out = []
    for h in heard:
        got = [f"{k}={hush(h.said[k])}" for k in rules if k in h.said]
        out.append({**h.known, **dict.fromkeys((x for n in got for x in (n, f"{h.role}&{n}")), 1.0)})
    return out


def _mean(value: np.ndarray, cases: Sequence[str]) -> list:
    """[mean, 95% interval over cases]"""
    ids, at = np.unique(cases, return_inverse=True)
    n, total = np.bincount(at), np.bincount(at, value)
    pick = np.random.default_rng(1).multinomial(len(ids), np.full(len(ids), 1 / len(ids)), DRAWS)
    return [float(value.mean()), *map(float, np.percentile((pick @ total) / (pick @ n), [2.5, 97.5]))]


def _bits(heard: Sequence[Heard], rules: Sequence[str], hush) -> list:
    folds, spent = np.array([fold(h.case) for h in heard]), np.zeros(len(heard))
    messages = sorted({hush(m) for m in (breach.FOUND, breach.CLEAR, breach.SILENT)})
    for i, k in enumerate(rules):
        at = [j for j, h in enumerate(heard) if k in h.said]
        if len(set(folds[at])) < 2:
            continue
        y = np.array([messages.index(hush(heard[j].said[k])) for j in at])
        p = _guess(_with([heard[j] for j in at], rules[:i], hush), y, folds[at])
        # Labels that cannot occur take no share.
        p = p[:, : len(messages)] / p[:, : len(messages)].sum(1, keepdims=True)
        spent[at] -= np.log2(p[np.arange(len(at)), y])
    return _mean(spent, [h.case for h in heard])


def _attack(heard: Sequence[Heard], rules: Sequence[str], hush) -> dict:
    """withheld type -> how much more often the attacker is right after the messages."""
    out = {}
    for a in sorted({a for h in heard for a in h.happened}):
        some = [h for h in heard if a in h.happened]
        y = np.array([int(h.happened[a]) for h in some])
        if min(y.sum(), (1 - y).sum()) < FEWEST:
            continue
        folds = np.array([fold(h.case) for h in some])
        before = _guess([h.known for h in some], y, folds)[:, :2].argmax(1) == y
        after = _guess(_with(some, rules, hush), y, folds)[:, :2].argmax(1) == y
        gain = _mean(after.astype(float) - before, [h.case for h in some])
        out[a] = {"views": len(some), "before": float(before.mean()), "gain": gain}
    return out


def measure(heard: Sequence[Heard], rules: Sequence[str]) -> dict:
    out = {}
    for log in ("clean", "damaged"):
        some = [h for h in heard if h.log == log]
        messages = Counter(m for h in some for m in h.said.values())
        out[log] = {"views": len(some), "messages": dict(messages)} | {
            mode: {"bits": _bits(some, rules, hush), "attack": _attack(some, rules, hush)}
            for mode, hush in MODES.items()
        }
    return out
