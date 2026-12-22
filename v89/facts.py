"""Views of a cohort, judged and reduced to counted signatures.

Situations: `clean` (the whole log, and one view per person who worked on the case),
`noise` (whole log, benchmark errors) with `both` (the same errors, seen by one such
person), and the training situations `random` and `random_limited` (noise.py, without and
with a person's rights).

On dev the invariants are nested: version g of a view of a case in fold f uses invariants
mined without folds f and g, so what is tested on fold g never touched it. Another cohort
has one version: invariants from all dev cases.
"""

import hashlib
from collections import Counter
from collections.abc import Container, Iterator, Mapping
from random import Random
from typing import NamedTuple

import numpy as np

from v5.graph import key
from v52 import controls
from v55 import engine
from v85 import baseline
from v88 import invariants
from v88.evaluate import FOLDS, fold

from . import noise, rights
from .gate import LABELS, PARTS, SCORED, Plan, signature
from .judge import judge, observe
from .kg import READ

TRAINING = ("random", "random_limited")
WHOLE, ROLE = ("clean", "whole"), ("clean", "role")
RANDOM, LIMITED = ("random", "random"), ("random_limited", "random")


class World(NamedTuple):
    logs: Mapping  # raw cases, the input of the benchmark generator
    clean: Mapping  # case key -> events in view order
    gold: Mapping  # case key -> rule -> verdict on the clean, whole log
    models: Mapping  # case key -> one invariant model per version
    policy: rights.Policy
    split: str


class View(NamedTuple):
    case: str
    family: tuple  # (situation, family)
    weight: int  # number of benchmark scenarios that show exactly this view
    rows: list
    access: rights.Access | None


class Table(NamedTuple):
    signatures: list
    cases: list
    families: list  # (situation, family)
    versions: list  # columns: signature, case, label, family, weight


def visible(logs: Mapping) -> dict:
    return {key(c): controls.visible(r) for c, r in logs.items()}


def reference(clean: Mapping) -> dict:
    """Closed-world verdicts on the clean log: a technical target, not a legal finding."""
    return {
        c: {k: y for k, y in controls.sql(r, True).items() if k in SCORED and y in LABELS}
        for c, r in clean.items()
    }


def mined(clean: Mapping) -> invariants.Model:
    """Invariants for cases outside this cohort."""
    return invariants.mine(invariants.profile(r) for r in clean.values())


def dev() -> World:
    logs, _ = baseline.inputs()
    clean = visible(logs)
    profiles = {c: invariants.profile(r) for c, r in clean.items()}
    nested = {}
    for f in range(FOLDS):
        for g in range(f, FOLDS):
            nested[f, g] = nested[g, f] = invariants.mine(
                p for c, p in profiles.items() if fold(c) not in (f, g)
            )
    models = {c: [nested[fold(c), g] for g in range(FOLDS)] for c in clean}
    policy = rights.approve(rights.propose(clean))
    return World(logs, clean, reference(clean), models, policy, "dev")


def pick(text: str, options: list) -> object:
    return options[int(hashlib.sha256(text.encode()).hexdigest(), 16) % len(options)]


def team(rows: list, policy: rights.Policy) -> list:
    return sorted({r.get(rights.RESOURCE) for r in rows} & policy.people.keys())


def limited(rows: list, person: str, policy: rights.Policy) -> tuple:
    access = rights.decide(policy, person, rights.HANDLE, rows)
    return access, rights.view(rows, access)


def benchmark(world: World, wanted: Container) -> Iterator[tuple]:
    """(case, view id, rows, family counts) for every distinct view of the wanted cases.

    The generator always gets the whole cohort: error rates are drawn over all its cases.
    """
    seen, rows_of = {}, {}
    for name, chosen, _, documents in engine.scenarios(world.logs, world.split):
        if documents:
            continue
        family = name.split("/")[0]
        for cid, (uid, rows) in chosen.items():
            if cid not in wanted or family == "clean":
                continue
            seen.setdefault((cid, uid), Counter())[family] += 1
            rows_of.setdefault((cid, uid), rows)
    for (cid, uid), families in seen.items():
        yield cid, uid, rows_of[cid, uid], families


def _benchmark_views(world, cases):
    for cid, uid, rows, families in benchmark(world, cases):
        for family, weight in families.items():
            yield View(cid, ("noise", family), weight, rows, None)
        if people := team(rows, world.policy):
            access, seen = limited(rows, pick("viewer" + uid, people), world.policy)
            for family, weight in families.items():
                yield View(cid, ("both", family), weight, seen, access)


def _clean_views(world, cases):
    for cid in cases:
        rows = world.clean[cid]
        yield View(cid, WHOLE, 1, rows, None)
        for person in team(rows, world.policy):
            access, seen = limited(rows, person, world.policy)
            yield View(cid, ROLE, 1, seen, access)


def _random_views(world, situation, cases):
    for cid in cases:
        for i in range(noise.COPIES):
            rng, access = Random(f"{situation}/{cid}/{i}"), None
            rows = noise.corrupt(world.clean[cid], rng)
            if situation == "random_limited":
                people = team(rows, world.policy)
                if not people:
                    continue
                access, rows = limited(rows, rng.choice(people), world.policy)
            if rows:
                yield View(cid, (situation, "random"), 1, rows, access)


def views(world: World, situation: str, cases: list) -> Iterator[View]:
    if situation == "clean":
        return _clean_views(world, cases)
    if situation == "noise":
        return _benchmark_views(world, cases)
    return _random_views(world, situation, cases)


def table(world: World, situation: str, shard: int = 0, shards: int = 1) -> Table:
    cases = sorted(world.clean)[shard::shards]
    known = world.policy.vocabulary | READ
    signatures, families = {}, {}
    where = {c: i for i, c in enumerate(cases)}
    cells = [Counter() for _ in next(iter(world.models.values()))]
    last, found = None, []
    for v in views(world, situation, cases):
        if last is not v.rows:  # the same view may count for several families
            hidden = rights.hidden(v.access, known) if v.access else frozenset()
            seen = observe(v.rows, hidden)
            found, last = [judge(seen, m) for m in world.models[v.case]], v.rows
        family = families.setdefault(v.family, len(families))
        for cell, findings in zip(cells, found, strict=True):
            for code, y in world.gold[v.case].items():
                s = signatures.setdefault(signature(findings[code]), len(signatures))
                cell[s, where[v.case], LABELS.index(y), family] += v.weight
    return Table(
        list(signatures),
        cases,
        list(families),
        [np.array([(*k, w) for k, w in c.items()], np.int32).reshape(-1, 5) for c in cells],
    )


def merge(tables: list[Table]) -> Table:
    signatures, cases, families = {}, {}, {}
    parts = [[] for _ in tables[0].versions]

    def index(known, names):
        return np.array([known.setdefault(x, len(known)) for x in names], np.int32)

    for t in tables:
        s, c, f = index(signatures, t.signatures), index(cases, t.cases), index(families, t.families)
        for part_, a in zip(parts, t.versions, strict=True):
            part_.append(np.c_[s[a[:, 0]], c[a[:, 1]], a[:, 2], f[a[:, 3]], a[:, 4]])
    return Table(list(signatures), list(cases), list(families), [np.vstack(p) for p in parts])


def plan(families: list) -> Plan:
    """What the release model learns from: clean logs, role views and random damage."""
    at = families.index
    return Plan(
        train=[at(WHOLE), at(ROLE), at(RANDOM), at(LIMITED)],
        calibrate={"whole": [[at(RANDOM)]], "limited": [[at(ROLE)], [at(LIMITED)]]},
    )


def parts(cases: list) -> np.ndarray:
    return np.array([int(c[8:16], 16) % PARTS for c in cases])


def verdicts(signatures: list) -> np.ndarray:
    return np.array([LABELS.index(s[1]) if s[1] in LABELS else len(LABELS) for s in signatures])
