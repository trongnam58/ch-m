"""Repairs restore what left a trace, and never invent compliance."""

import pytest

from v90.core import sql as controls
from v90.core.graph import ACT, CREATE, TIME
from v90.logic.assumptions import NO, UNK, YES

from .. import plant, repair
from .conftest import loan, raw


def without(rows, *acts):
    return [r for r in rows if r[ACT] not in acts]


def test_a_lost_event_comes_back_from_its_partner(known, rows):
    gaps = list(repair.gaps(without(rows, "A_Pending"), known.same))
    assert "O_Accepted" in {g.event for g in gaps}
    shared, notes, log = repair.verdicts(without(rows, "O_Accepted"), known)
    assert ("restored", "O_Accepted") in notes
    assert any(r[ACT] == "O_Accepted" and repair.WITNESS in r for r in log)
    assert not list(repair.gaps(rows, known.same))


def test_a_sound_log_keeps_its_verdicts(known, rows):
    shared, _, _ = repair.verdicts(rows, known)
    sql = controls.sql(rows, True)
    assert {k: v for k, v in shared.items() if v != sql[k]} == {}


def test_an_empty_or_timeless_view_gives_no_verdict_and_no_error(known, rows):
    for view in ([], [{**r, TIME: None} for r in rows]):
        shared, _, _ = repair.verdicts(view, known)
        assert set(shared.values()) <= {UNK, *controls.sql(rows, True).values()}


@pytest.mark.parametrize("code", sorted(repair.NEED))
def test_a_true_violation_is_never_repaired_into_compliance(known, code):
    """Whatever the process really skipped or did wrong, no repair may call it satisfied."""
    import random

    logs = [loan()]
    events = plant.pool(logs)
    for how, bad in plant.broken(loan(), code, events, random.Random(3)):
        if how in plant.MISSING:
            continue  # looks like a lost record; the release model weighs that
        shared, _, _ = repair.verdicts(bad, known)
        assert controls.sql(bad, True)[code] == NO
        assert shared[code] != YES, how


def test_a_restored_event_never_fulfils_its_own_duty(known):
    for code, need in repair.NEED.items():
        bad = without(controls.visible(raw()), *need)
        if not bad or controls.sql(bad, True).get(code) != NO:
            continue
        shared, notes, _ = repair.verdicts(bad, known)
        if any(kind == "restored" and act in need for kind, act in notes):
            assert shared[code] != YES, code


def test_an_offer_named_only_by_later_events_is_created_again(known, rows):
    _, notes, log = repair.verdicts(without(rows, CREATE), known)
    assert ("restored", CREATE) in notes
    assert sum(r[ACT] == CREATE for r in log) == 1


def test_a_repeated_step_is_not_moved_away_to_excuse_another_offer(known):
    """One offer sent twice and another never sent: the second is a violation on record."""
    rows, last = loan(), loan()[-1]
    first = next(r for r in rows if r[ACT] == CREATE)
    sent = next(r for r in rows if r[ACT] == "O_Sent (mail and online)")
    other = {**first, "EventID": "E40", TIME: "2016-01-04T12:00:00+00:00"}
    again = {**sent, "EventID": "E41", TIME: "2016-01-08T09:00:00+00:00"}
    bad = controls.visible([*rows, other, again, {**last, "EventID": "E42"}])
    sql = controls.sql(bad, True)
    shared, notes, _ = repair.verdicts(bad, known)
    assert ("relink", sent[ACT]) in notes
    broken = {k for k in repair.RULES if sql[k] == NO}
    assert broken and not {k for k in broken if shared[k] == YES}


def test_the_order_a_rule_checks_is_not_learned(known):
    checked = {p for p in repair.PAIRS if CREATE not in p}
    assert not {p for p in known.order if frozenset(p) in checked}
