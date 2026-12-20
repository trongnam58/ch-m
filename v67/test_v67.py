"""Use development traces and abstract matching domains only. No additional cases."""
from dataclasses import replace
from itertools import permutations, product

import pytest

from v5.graph import CASE, ACT, CREATE, CREATED, SENT, ONLINE, TERMINAL, catalog
from v60.policy import Grant
from v66.bounds import GAP, POS, NEG, Projection
from v66.run import read
from .matching import Budget, Inventory, assignments, consensus
from .policy import classify
from .service import summary


@pytest.fixture(scope="module")
def dev():
    return read(dev=True)


@pytest.fixture(scope="module")
def gaps(dev):
    result = []
    for q in dev:
        rows, code = q["events"], q["rule_id"]
        a = classify(rows, code, q["retrieved_chunk"].get("text", ""))
        if a.gap:
            result.append((Projection(rows), catalog()[code], a))
    assert result
    return result


def test_matching_enumeration():
    domains = {3: (0, 1), 4: (1, 2), 5: (0, 1)}
    assert len(list(assignments(domains, Budget()))) == 2
    assert len(list(assignments(domains, Budget(), distinct=False))) == 8
    assert list(assignments({2: ()}, Budget())) == []
    assert list(assignments({}, Budget())) == [{}]


def brute_force(trace, rule, repeat):
    """Independent Cartesian oracle using direct timestamp comparisons."""
    by, t = trace.by, trace.times
    origins, registered = by[CREATE], by[CREATED]
    ends = [i for i, row in enumerate(trace.rows) if row[ACT] in TERMINAL]
    sends = by[SENT] + by[ONLINE]

    def allowed(i, j):
        return (t[i] <= t[j] or
                {trace.rows[i][ACT], trace.rows[j][ACT]} == {rule.a, rule.b})

    for closing in permutations(ends):
        stop = dict(zip(origins, closing, strict=True))
        if not all(allowed(c, stop[c]) for c in origins):
            continue
        for reg in permutations(origins):
            for dispatch in product(origins, repeat=len(sends)):
                if not repeat and len(set(dispatch)) != len(sends):
                    continue
                mapping = dict(zip(registered + sends, reg + dispatch, strict=True))
                if all(allowed(c, i) and allowed(i, stop[c]) for i, c in mapping.items()):
                    mapping.update((stop[c], c) for c in origins)
                    mapping.update((c, c) for c in origins)
                    yield tuple(sorted(mapping.items()))


@pytest.mark.parametrize("repeat", [False, True])
def test_worlds_agree_with_independent_oracle(gaps, repeat):
    for trace, rule, a in gaps:
        inv = Inventory(trace, rule)
        if inv.reject():
            continue
        got = [tuple(sorted(w.items())) for w in inv.worlds(Budget(), repeat=repeat)]
        assert len(got) == (a.repeated if repeat else a.once).worlds
        assert len(got) == len(set(got))
        assert sorted(got) == sorted(brute_force(trace, rule, repeat))


def test_never_promote_incomplete_search(gaps):
    for trace, rule, a in gaps:
        if a.once.worlds:
            found = consensus(trace, rule, a.projected, budget=Budget(0))
            assert (found.label, found.reason) == (GAP, "search_limit")
    trace, rule, a = next(x for x in gaps if x[2].once.worlds > 1)
    # A stopped prefix may include a valid first world. It is still unusable.
    budget = Budget()
    next(Inventory(trace, rule).worlds(budget))
    used = 50_000 - budget.remaining
    assert consensus(trace, rule, a.projected, budget=Budget(used)).reason == "search_limit"


def test_no_vacuous_inference_or_polarity_switch(gaps):
    assert any(a.once.reason == "unbalanced_inventory" for _, _, a in gaps)
    assert any(a.once.yes and a.once.no for _, _, a in gaps)
    for trace, rule, a in gaps:
        if not a.once.worlds or (a.repeated.yes and a.repeated.no):
            assert a.conditional == GAP
        if a.conditional in (POS, NEG):
            assert a.conditional == a.projected
            assert a.repeated.worlds >= a.once.worlds > 0
            assert not a.repeated.unknown
            opposite = NEG if a.projected == POS else POS
            assert consensus(trace, rule, opposite).reason == "trace_mapping_conflict"


def test_query_is_not_a_matching_condition(gaps):
    for trace, rule, a in gaps:
        inv = Inventory(trace, rule)
        for i in trace.by[rule.a]:
            for j in trace.by[rule.b]:
                assert inv.possible(i, j) and inv.possible(j, i)
        other = replace(rule, key="other", days=0, guard=("MonthlyCost", ">", 0))
        assert list(inv.worlds(Budget())) == list(Inventory(trace, other).worlds(Budget()))


def test_order_and_prior_are_preserved(dev):
    from v66.policy import classify as original
    for q in dev:
        rows, code, text = q["events"], q["rule_id"], q["retrieved_chunk"].get("text", "")
        a = classify(rows, code, text)
        assert classify(rows[::-1], code, text) == a
        observed, old = original(rows, code, text)
        assert (a.projected, a.open_inventory) == (observed.label, old.label)
        if not a.gap:
            assert a.conditional == a.open_inventory


def test_work_phase_cannot_be_imputed(dev):
    rule = catalog()["R12"]
    trace = next(Projection(q["events"]) for q in dev
                 if any(r[ACT] == rule.a for r in q["events"]))
    assert consensus(trace, rule, POS).reason == "completion_unobserved"


def test_private_offsets_are_not_access_rights(dev):
    for q in dev:
        rows = q["events"]
        base = Grant(rows[0][CASE], "auditor", "audit", True, False, False,
                     frozenset(map(str, range(len(rows)))))
        assert summary(rows, base, q["rule_id"]) == {"kind": "withheld"}
