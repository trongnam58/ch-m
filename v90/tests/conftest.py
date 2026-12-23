"""The small synthetic cases of v8.9, with dependencies. No dev or reserved data."""

import numpy as np
import pytest

from v90.base.gate import BUDGET
from v90.base.tests.conftest import loan, raw, rows, small  # noqa: F401 - shared fixtures
from v90.base.tests.test_rights import policy  # noqa: F401 - shared fixture

from .. import evaluate, facts, gate, repair


def dependencies():
    return repair.mine([loan()] * 12)


@pytest.fixture(scope="session")
def known():
    return dependencies()


@pytest.fixture(scope="session")
def world(small, known):  # noqa: F811
    return facts.World(small, {c: [known] for c in small.clean})


def flat_gate(cut, broken=()):
    """Gives every statement one chance in three, so `cut` alone releases all or nothing."""
    cuts = {f"{v}|{s}": cut for v in ("whole", "limited") for s in ("decides", "inactive")}
    cuts = dict.fromkeys(evaluate.BUDGETS, cuts)
    return gate.Gate({"one": 0}, np.zeros((1, 3)), cuts, frozenset(broken), BUDGET)
