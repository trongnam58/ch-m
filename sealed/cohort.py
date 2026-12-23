"""The sealed cohort as v9.0 reads a cohort, and a stand-in for the rehearsal.

Only `sealed()` reads D4. Roles, invariants, dependencies and models all come from the dev
cases, so nothing is learned from a sealed case. A person who is not in the dev policy has no
role, so a sealed case gives a limited view only for people already seen on dev.
"""

from collections.abc import Mapping
from unittest.mock import patch

from v90 import facts, repair
from v90.base import facts as facts89
from v90.core.graph import key
from v90.protocol import ERROR_CASES

SPLIT = "D4"
STAND_IN = 512


def world(logs: Mapping, error_cases: int = ERROR_CASES) -> facts.World:
    dev = facts89.dev()
    model, known = facts89.mined(dev.clean), repair.mine(dev.clean.values())
    clean = facts89.visible(logs)
    if clean.keys() & dev.clean.keys():
        raise ValueError("A dev case is in this cohort")
    first = sorted(logs, key=lambda c: key("v60-eval", c))[:error_cases]
    base = facts89.World(
        logs={c: logs[c] for c in first},
        clean=clean,
        gold=facts89.reference(clean),
        models={c: [model] for c in clean},
        policy=dev.policy,
        split=SPLIT,
    )
    return facts.World(base, {c: [known] for c in clean})


def sealed() -> tuple[dict, dict]:
    """Reads D4. The v5.2 loader checks the commitment and drops near copies of dev cases."""
    from v52 import release as provider

    return provider.load("heldout", True)


def stand_in() -> tuple[dict, dict]:
    """External cases through the reader the sealed loader uses, its filters included. No sealed case."""
    from argparse import Namespace

    from v38 import release as v38
    from v39 import experiment
    from v39 import release as v39
    from v90.base.external import PUBLIC
    from v90.core.cohort import select
    from v90.core.graph import CASE
    from v401.cohort import PACKETS, identifiers

    frame, audit = select(v38.OFFICIAL, PUBLIC, "external", STAND_IN)
    chosen = set(frame[CASE].astype(str))
    # The reader draws its cases from what is not excluded, so exclude everything else.
    others = identifiers(v38.OFFICIAL, v38.c.CONFIG["official_sha256"]) - chosen
    if len(chosen) != STAND_IN:
        raise ValueError("Not enough external cases")
    load = v38.m.load

    def only_chosen(path, sha, ids=None):
        if ids is not None and not set(ids) <= chosen:
            raise ValueError("The rehearsal asked for a case outside the external ones")
        return load(path, sha, ids)

    outside = patch.object(v38.d4, "source_exclusions", lambda packets: set(others))
    with outside, patch.object(v38.m, "load", only_chosen):
        logs, sample, _ = v39.dataset(Namespace(review_protocols=PACKETS), True)
    kept, dropped = experiment.cohort(v38.dev(), logs, False)
    sample |= {
        "shifted_aliases_removed": dropped,
        "evaluated_cases": len(kept),
        "stand_in": audit["selection"],
    }
    return {c: logs[c] for c in kept}, sample
