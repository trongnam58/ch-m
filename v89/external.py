"""Real cases outside dev, outside the reserved split and outside every reviewed set.

Owner run, offline. The first cases only propose roles; everything is measured on the
others, and benchmark errors and case studies on the first of those. Invariants and the
release model come from the 125 dev cases and are not refitted. `v60.data.select`
recomputes the reserved list from identifiers and excludes it before any event is read.

These cases are not unseen: v6.0 to v6.5 and v8.0 processed them in aggregate. Nothing in
v8.9 was fitted or chosen on them.
"""

from pathlib import Path

from v5.graph import CASE, key
from v60.data import select

from . import facts, rights
from .protocol import CASES, ERROR_CASES, POLICY_CASES

PUBLIC = Path("downloads/loan_sources/Kienquang_1310a41/benchmark_items.json")


def load(
    path: Path,
    public: Path = PUBLIC,
    policy_cases: int = POLICY_CASES,
    cases: int = CASES,
    error_cases: int = ERROR_CASES,
) -> tuple[facts.World, dict]:
    if policy_cases < 1 or not 1 <= error_cases <= cases:
        raise ValueError("Every part needs cases")
    frame, audit = select(path, public, "external", policy_cases + cases)
    frame = frame.reset_index(drop=True)
    frame["_position"] = range(len(frame))
    logs = {str(c): part.to_dict("records") for c, part in frame.groupby(CASE, sort=False)}
    order = sorted(logs, key=lambda c: key("v60-eval", c))
    for_roles, measured = order[:policy_cases], order[policy_cases:]
    if len(measured) != cases or not audit["reserved_verified"]:
        raise ValueError("Unexpected cohort")
    dev = facts.dev()
    model = facts.mined(dev.clean)
    policy = rights.approve(rights.propose(facts.visible({c: logs[c] for c in for_roles})))
    clean = facts.visible({c: logs[c] for c in measured})
    if clean.keys() & dev.clean.keys():
        raise ValueError("A dev case is in the external cohort")
    world = facts.World(
        logs={c: logs[c] for c in measured[:error_cases]},
        clean=clean,
        gold=facts.reference(clean),
        models={c: [model] for c in clean},
        policy=policy,
        split="external",
    )
    return world, audit | {"policy_cases": policy_cases}
