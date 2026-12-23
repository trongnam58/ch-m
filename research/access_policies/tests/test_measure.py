"""Wider policies show more, and a changed published number stops the run. Synthetic cases."""

import copy

import numpy as np
import pytest

from v90 import facts
from v90.base import rights
from v90.base.tests.conftest import small  # noqa: F401 - shared fixture
from v90.tests.conftest import flat_gate, known, world  # noqa: F401 - shared fixtures

from .. import measure


@pytest.fixture(scope="module")
def found(world):  # noqa: F811
    fitted = flat_gate(0.3)
    out = {}
    nobody = rights.approve(
        measure.replace(world.base.policy, roles=dict.fromkeys(world.base.policy.roles, frozenset()))
    )
    for name, policy in ((measure.PUBLISHED, world.base.policy), ("own", nobody)):
        under = world._replace(base=world.base._replace(policy=policy))
        table = facts.merge([facts.table(under, s) for s in ("noise", "clean")])
        learned = [measure.evaluate.gate.Learned(fitted.weights, fitted.all_cuts, frozenset())]
        out[name] = {
            "in view": measure.in_view(world.base.clean, policy),
            "methods": measure.tally(table, fitted.columns, learned, frozenset({"R07"})),
        }
    return out


def test_less_access_shows_less_and_leaves_whole_logs_alone(found, world):  # noqa: F811
    own, base, policy = found["own"], found[measure.PUBLISHED], world.base.policy
    everything = rights.approve(measure.replace(policy, roles=dict.fromkeys(policy.roles, policy.vocabulary)))
    assert 0 < own["in view"] <= base["in view"] < measure.in_view(world.base.clean, everything) == 1
    for scope in ("clean", "common"):
        assert own["methods"]["all"][scope] == base["methods"]["all"][scope]


def test_every_policy_keeps_the_same_people(world):  # noqa: F811
    logs = {f"{c}{i}": rows for i in range(4) for c, rows in world.base.clean.items()}
    made = measure.policies(logs)
    assert set(made) == set(measure.TITLES)
    assert len({frozenset(p.people) for p in made.values()}) == 1
    assert not any(made["own"].roles.values())
    shares = [measure.in_view(logs, made[n]) for n in ("own", measure.PUBLISHED)]
    assert np.all(np.diff(shares) >= 0)


def test_the_published_counts_must_come_back(found):
    published = {"methods": copy.deepcopy(found[measure.PUBLISHED]["methods"])}
    measure.check(found, published)
    published["methods"]["all"]["rights"]["sql"]["wrong"] += 1
    with pytest.raises(SystemExit, match="all, rights, sql"):
        measure.check(found, published)


def test_the_report_has_a_row_per_policy(found):
    text = measure.report(found)
    assert text.count(measure.TITLES["own"]) == 7 and "None" not in text and "nan" not in text
