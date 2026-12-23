"""Which cases are read, in which order. D4 is taken out by identifier before any event is read.

The order is the one of the external run: its first 125 cases propose the roles, the next 1000
were measured there, and every case after them is new to v9.0. The first batch of each part
repeats external cases, so a machine that gives other numbers is found before anything new counts.
"""

import json
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import pandas as pd

from v90 import facts, repair
from v90.base import facts as facts89
from v90.base import rights
from v90.base.external import PUBLIC
from v90.core import cohort as reader
from v90.core.graph import CASE, ROOT, key, sha
from v90.protocol import CASES, POLICY_CASES
from v90.protocol import ERROR_CASES as REPEATED_ERRORS

ERROR_CASES = 3000
SIZE = {"clean": 500, "errors": 300}  # 300 is the external error cohort: rates are drawn over a batch
EXTERNAL = "df3491c7576ab4fe6cab6dd920b78370d75c6613af0553c3de4da3e2435f9451"


def _drawn(seed: str, n: int, population: set) -> set:
    def priority(cid: str) -> tuple:
        return sha(json.dumps([seed, cid], ensure_ascii=False).encode()), cid

    return set(sorted(population, key=priority)[:n])


@lru_cache(maxsize=1)
def order(path: Path) -> list[str]:
    """`v90.core.cohort.select` without its events, checked against the same commitments."""
    reader.require(reader.digest(path) == reader.EVENTS_SHA, "Unexpected BPIC2017 source")
    stamp = reader._pinned(reader.STAMP, reader.STAMP_SHA, "Unexpected reserved commitment")
    items = reader._pinned(ROOT / PUBLIC, reader.ITEMS_SHA, "Benchmark drift")
    population = set(pd.read_parquet(path, columns=[CASE])[CASE].astype(str))
    pilot = _drawn("art8-pilot-v1", 30, population)
    reviewed = pilot | _drawn("art8-holdout-v1", 100, population - pilot)
    # The published benchmark holds the dev cases too.
    exclude = reviewed | {t["events"][0][CASE] for t in items}
    reader.require(key(sorted(exclude)) == stamp["exclusion_digest"], "Exclusions differ")
    reserved = sorted(population - exclude, key=lambda c: key(stamp["seed"], c))[: stamp["size"]]
    reader.require(key(reserved) == stamp["ids_digest"], "Reserved identifiers differ")
    cases = sorted(population - exclude - set(reserved), key=lambda c: key("v60-eval", c))
    reader.require(key(cases[: POLICY_CASES + CASES]) == EXTERNAL, "The external cases differ")
    return cases


def batches(cases: list[str], part: str) -> list[list[str]]:
    """The repeated external cases first, then the new ones."""
    again = CASES if part == "clean" else REPEATED_ERRORS
    new = cases[POLICY_CASES + CASES :]
    if part == "errors":
        new = new[:ERROR_CASES]
    size = SIZE[part]
    repeated = cases[POLICY_CASES : POLICY_CASES + again]
    return [repeated, *(new[i : i + size] for i in range(0, len(new), size))]


def companions(cases: list[str], ids: list[str]) -> list[str]:
    """External cases that fill an error batch up to the 1000 clean logs of the external run."""
    external = cases[POLICY_CASES : POLICY_CASES + CASES]
    return [c for c in external[len(ids) :] if c not in ids]


def events(path: Path, ids: list[str]) -> dict[str, list]:
    if not set(ids) <= set(order(path)):
        raise ValueError("A case outside the allowed ones was asked for")
    frame = pd.read_parquet(path, filters=[(CASE, "in", sorted(ids))]).reset_index(drop=True)
    frame["_position"] = range(len(frame))
    logs = {str(c): part.to_dict("records") for c, part in frame.groupby(CASE, sort=False)}
    reader.require(logs.keys() == set(ids), "Selection drift")
    return {c: logs[c] for c in ids}


@lru_cache(maxsize=1)
def _learned(path: Path) -> tuple:
    """(roles of the external run, invariants and dependencies of dev)"""
    dev = facts89.visible(reader.dev())
    policy = rights.approve(rights.propose(facts89.visible(events(path, order(path)[:POLICY_CASES]))))
    return policy, facts89.mined(dev), repair.mine(dev.values())


def world(path: Path, ids: list[str], beside: Sequence[str] = ()) -> facts.World:
    """`beside`: cases that only lend events to planted violations and set how many are planted."""
    policy, model, known = _learned(path)
    # The role cases are read along as in the external run: errors F1 to F9 are drawn by row number.
    read = events(path, [*order(path)[:POLICY_CASES], *ids, *beside])
    logs, clean = {c: read[c] for c in ids}, facts89.visible({c: read[c] for c in (*ids, *beside)})
    base = facts89.World(logs, clean, facts89.reference(clean), {c: [model] for c in clean}, policy, "wide")
    return facts.World(base, {c: [known] for c in clean})
