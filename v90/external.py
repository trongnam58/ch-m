"""The external cohort of v8.9 with v9.0 dependencies. Owner run, offline, no D4.

Roles come from as many cases as on dev: the more cases propose them, the wider the
proposed roles get, and what a role may see drives every result under rights.
"""

from pathlib import Path

from . import facts, repair
from .base import external as external89
from .base import facts as facts89
from .protocol import CASES, ERROR_CASES, POLICY_CASES


def load(
    path: Path,
    public: Path = external89.PUBLIC,
    policy_cases: int = POLICY_CASES,
    cases: int = CASES,
    error_cases: int = ERROR_CASES,
) -> tuple[facts.World, dict]:
    base, audit = external89.load(path, public, policy_cases, cases, error_cases)
    known = repair.mine(facts89.dev().clean.values())
    return facts.World(base, {c: [known] for c in base.clean}), audit
