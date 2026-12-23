"""3,000 real cases not used to build or tune v10. D4 is taken out before any event is read.

They are not unseen: v6.0 to v6.5 and v8.0 ran over them in aggregate, and the clean part of the wide
run covers them too.

The order is the published one of v9.0's external run, whose first 1,125 cases are left out. The
cases are taken from its END, so they are not the 3,000 on which the wide run plants its errors.
The reviewed cases and the public benchmark are excluded by `v90.core.cohort` as before.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pandas as pd

from v90 import facts, gate, output, repair
from v90.base import facts as facts89
from v90.base import rights
from v90.base.external import PUBLIC
from v90.core import cohort
from v90.core.graph import CASE, ROOT, key, sha
from v90.protocol import CASES, POLICY_CASES

EVENTS = Path.home() / "nsai_archive_bpic2017" / "data" / "interim" / "bpic2017_events.parquet"
NEW, BATCH = 3000, 500
EXTERNAL = "df3491c7576ab4fe6cab6dd920b78370d75c6613af0553c3de4da3e2435f9451"  # its 1,125 cases, in order


def _drawn(seed: str, n: int, population: set) -> set:
    return set(
        sorted(population, key=lambda c: (sha(json.dumps([seed, c], ensure_ascii=False).encode()), c))[:n]
    )


def order(path: Path) -> list[str]:
    """Every case outside D4, dev, the public benchmark and the reviewed sets. Reads identifiers only."""
    cohort.require(cohort.digest(path) == cohort.EVENTS_SHA, "Unexpected BPIC2017 source")
    stamp = cohort._pinned(cohort.STAMP, cohort.STAMP_SHA, "Unexpected reserved commitment")
    items = cohort._pinned(ROOT / PUBLIC, cohort.ITEMS_SHA, "Benchmark drift")
    population = set(pd.read_parquet(path, columns=[CASE])[CASE].astype(str))
    pilot = _drawn("art8-pilot-v1", 30, population)
    exclude = (
        pilot | _drawn("art8-holdout-v1", 100, population - pilot) | {t["events"][0][CASE] for t in items}
    )
    cohort.require(key(sorted(exclude)) == stamp["exclusion_digest"], "Exclusions differ")
    reserved = sorted(population - exclude, key=lambda c: key(stamp["seed"], c))[: stamp["size"]]
    cohort.require(key(reserved) == stamp["ids_digest"], "Reserved identifiers differ")
    cases = sorted(population - exclude - set(reserved), key=lambda c: key("v60-eval", c))
    cohort.require(key(cases[: POLICY_CASES + CASES]) == EXTERNAL, "The external cases differ")
    return cases


def _events(path: Path, ids: list[str]) -> dict[str, list]:
    frame = pd.read_parquet(path, filters=[(CASE, "in", sorted(ids))]).reset_index(drop=True)
    frame["_position"] = range(len(frame))
    logs = {str(c): part.to_dict("records") for c, part in frame.groupby(CASE, sort=False)}
    cohort.require(logs.keys() == set(ids), "Selection drift")
    return {c: logs[c] for c in ids}


def release() -> gate.Gate:
    folder = output.RESULTS / "dev"
    if issues := output.problems(folder):
        raise SystemExit("Cần kết quả dev còn nguyên của v9.0:\n" + "\n".join(issues))
    return gate.load((folder / output.MODEL).read_text(encoding="utf-8"))


def new(path: Path) -> tuple[str, Iterator[facts.World]]:
    """(digest of the chosen cases, one world per batch). Roles as in the external run, the rest from dev."""
    cases = order(path)
    chosen = cases[POLICY_CASES + CASES :][-NEW:]
    cohort.require(len(chosen) == NEW, "Too few cases")
    dev = facts89.visible(cohort.dev())
    model, known = facts89.mined(dev), repair.mine(dev.values())
    policy = rights.approve(rights.propose(facts89.visible(_events(path, cases[:POLICY_CASES]))))

    def worlds() -> Iterator[facts.World]:
        for i in range(0, NEW, BATCH):
            clean = facts89.visible(_events(path, chosen[i : i + BATCH]))
            models = {c: [model] for c in clean}
            base = facts89.World({}, clean, facts89.reference(clean), models, policy, "v10 new")
            yield facts.World(base, {c: [known] for c in clean})

    return key(chosen), worlds()
