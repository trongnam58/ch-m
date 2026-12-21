"""Tests for the research code, without BPIC input or network credentials."""

from itertools import combinations, permutations
from types import SimpleNamespace

import pytest

from research.bpic86_limits.bottlenecks import frontier, possible_window
from research.bpic86_limits.robust import impossible
from v5.graph import DAY, LIFE, ONLINE, SENT, catalog
from v5.symbolic import close_in_time
from v80.core import Case
from v82.samples import fixture
from v86.evidence import call_window


def graph(triggers, sends):
    return SimpleNamespace(
        rules=catalog(),
        members=lambda _: triggers,
        events=sends,
    )


@pytest.mark.parametrize("code", ["R05", "R07", "R09", "R16"])
def test_relaxed_match_agrees_with_exhaustive_search(code):
    rule = catalog()[code]
    reverse = rule.template.endswith("Precedence")
    for n in (1, 2, 3):
        for times in combinations((0, 1, 12, 31, 35), n):
            triggers = [
                SimpleNamespace(time=t * DAY, owner=str(i)) for i, t in enumerate(times)
            ]
            for size in range(5):
                for stamps in combinations((0, 1, 2, 12, 31, 40), size):
                    sends = [SimpleNamespace(time=t * DAY, act=SENT) for t in stamps]
                    match = any(
                        all(
                            (
                                close_in_time(s, t, rule)
                                if reverse
                                else close_in_time(t, s, rule)
                            )
                            for s, t in zip(order, triggers)
                        )
                        for order in permutations(sends, n)
                    )
                    assert impossible(graph(triggers, sends), code) == (not match)


def test_an_online_dispatch_only_counts_under_the_other_specification():
    g = graph(
        [SimpleNamespace(time=10, owner="o")], [SimpleNamespace(time=4, act=ONLINE)]
    )
    assert impossible(g, "R16")
    assert not impossible(g, "R16", either=True)
    g.members(None).append(SimpleNamespace(time=11, owner="o"))
    assert not impossible(g, "R16")


@pytest.mark.parametrize(
    "life", ["start", "schedule", "resume", "suspend", "ate_abort"]
)
def test_known_intermediate_state_allows_a_question_never_a_verdict(life):
    rows = fixture()[:-2]
    rows[4][LIFE] = life
    c = Case(rows)
    task = c.record["pending"]["R12"]["tasks"][0]
    assert call_window(c, task) is None
    assert possible_window(c, task)
    assert c.record["decisions"]["R12"] == "UNKNOWN"


def test_financial_clearance_needs_all_registers_and_independent_technical_review():
    inventory = [
        ({"R20": 1, "R21": 2}, {"R20", "R21"}, 5, True),
        ({"R14": 1, "R21": 1}, {"R21"}, 4, False),
    ]
    v = frontier(inventory)
    assert v["R20"]["cases_no_finance_debt"] == 0
    assert v["R21"]["cases_no_finance_debt"] == 0
    assert v["R20+R21"]["cases_no_finance_debt"] == 1
    assert v["R14+R20+R21"]["cases_no_finance_or_pending"] == 0
