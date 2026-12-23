"""Verdicts on a view: sound when supported, honest about what is hidden."""

import random

import pytest

from v90.core import cohort
from v90.core import sql as controls
from v90.core.graph import ACT, CODES, CREATE, LIFE, TIME, catalog, key
from v90.logic import checks, invariants, tiers
from v90.logic.assumptions import LINKED, OFF, UNK, VERDICTS, atom, kind

from .. import judge, rights
from .conftest import RES, event, loan

EMPTY = invariants.mine([invariants.profile([])])
TYPES = sorted({a for r in catalog().values() for a in (r.a, r.b) if a})


def look(rows, access, known=TYPES):
    return judge.observe(rights.view(rows, access), rights.hidden(access, known))


def random_log(rng):
    offers = [f"E{i}" for i in range(rng.randint(1, 3))]
    rows = []
    for n in range(rng.randint(3, 14)):
        act = rng.choice(TYPES)
        if act == CREATE:
            continue
        rows.append(
            event(
                100 + n,
                act,
                rng.randint(2, 28),
                rng.choice(("User_2", "User_3")),
                rng.choice(offers) if act.startswith("O_") else None,
                rng.choice(("complete", "complete", "schedule")),
            )
        )
    for o in offers:
        rows.append(
            {
                **event(
                    0,
                    CREATE,
                    rng.randint(1, 20),
                    rng.choice(("User_2", "User_3")),
                    CreditScore=rng.choice((0.0, 900.0)),
                    OfferedAmount=9000.0,
                    MonthlyCost=rng.choice((0.0, 200.0)),
                    NumberOfTerms=48.0,
                    Selected=rng.random() < 0.5,
                ),
                "EventID": o,
            }
        )
    return controls.visible(rows)


def test_a_supported_verdict_on_a_view_is_the_verdict_on_the_log():
    """No mined knowledge here, so nothing is assumed about the process."""
    rng = random.Random(89)
    supported = differs = 0
    for _ in range(500):
        rows = random_log(rng)
        visible = frozenset(rng.sample(TYPES, rng.randint(3, len(TYPES) - 1)))
        access = rights.Access("User_2", "VT1", rights.HANDLE, visible)
        full = controls.sql(rows, True)
        found = judge.judge(look(rows, access), EMPTY)
        for code in CODES:
            f = found[code]
            differs += f.verdict != full[code]
            if f.supported and f.verdict in VERDICTS:
                supported += 1
                assert f.verdict == full[code], (code, f)
    assert supported > 1000 and differs > 1000  # both kinds occur, so the test has teeth


def test_without_limits_the_tiers_of_v88_are_unchanged(rows):
    for r in (rows, [x for x in rows if x[ACT] != "O_Accepted"], rows[:3]):
        found = judge.judge(judge.observe(r), EMPTY)
        refuted, tested = checks.integrity(r)
        ev = tiers.Evidence(frozenset(x[ACT] for x in r), frozenset(x[ACT] for x in r), refuted, tested)
        ref, tst, _ = invariants.assess(EMPTY, invariants.profile(r))
        ev = tiers.Evidence(ev.present, ev.complete, refuted | ref, (tested | tst) - refuted - ref)
        for code, verdict in controls.sql(r, True).items():
            assert found[code].tier == tiers.classify(code, verdict, None, ev).tier


def test_hidden_evidence_is_named_as_hidden_not_as_a_log_error(rows):
    model = invariants.mine([invariants.profile(loan())] * 6)
    access = rights.Access("User_3", "VT2", rights.HANDLE, frozenset({"A_Pending", "O_Accepted"}))
    found = judge.judge(look(rows, access), model)
    assert found["R07"].hidden and not found["R07"].doubted
    assert not any(f.doubted for f in found.values())


def test_a_real_error_in_the_view_is_still_a_doubt(rows):
    access = rights.Access("User_3", "VT2", rights.HANDLE, frozenset({"A_Pending", "O_Accepted"}))
    broken = [{**r, "OfferID": None} if r[ACT] == "O_Accepted" else r for r in rows]
    assert atom(LINKED, "O_Accepted") in judge.doubts(look(broken, access), EMPTY)
    assert not judge.doubts(look(rows, access), EMPTY)


def test_rights_never_raise_a_doubt_on_real_logs():
    """On clean dev cases a role view may not look like a damaged log."""
    try:
        logs = cohort.dev()
    except FileNotFoundError as e:
        pytest.skip(f"dev data is not in Git, see README.md: {e.filename}")
    clean = {key(c): controls.visible(r) for c, r in logs.items()}
    model = invariants.mine(invariants.profile(r) for r in clean.values())
    policy = rights.approve(rights.propose(clean))
    known = policy.vocabulary | set(TYPES)
    views = 0
    for rows in clean.values():
        on_log = judge.doubts(judge.observe(rows), model)
        for person in {r[RES] for r in rows} & policy.people.keys():
            access = rights.decide(policy, person, rights.HANDLE, rows)
            assert judge.doubts(look(rows, access, known), model) <= on_log
            views += 1
    assert views == 773


@pytest.mark.parametrize("rows_", [[], [event(1, "X_Unknown", 1, "User_2")]])
def test_an_empty_or_foreign_view_still_answers(rows_):
    found = judge.judge(judge.observe(rows_, frozenset(TYPES)), EMPTY)
    assert set(found) == set(CODES)
    assert {f.verdict for f in found.values()} <= {OFF, UNK, "VIOLATION", "SATISFIED"}
    assert not any(f.supported for f in found.values() if f.verdict == OFF)


def test_a_missing_time_stays_a_doubt_when_creations_are_hidden(rows):
    broken = [{**r, TIME: None} if r[ACT] == "O_Accepted" else r for r in rows]
    access = rights.Access("User_3", "VT2", rights.HANDLE, frozenset({"O_Accepted"}))
    assert "timed" in {kind(a) for a in judge.doubts(look(broken, access), EMPTY)}
    assert all(r[LIFE] == "complete" for r in rows)
