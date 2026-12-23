"""The release model on synthetic counts: budget respected, nothing unseen concluded."""

import json
import random
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from v90.core import sql as controls
from v90.core.graph import ACT, CREATE, TIME

from .. import gate, noise
from ..judge import Finding
from .conftest import loan

CLUES = (0,) * 13


def finding(verdict="SATISFIED", doubted=(), hidden=()):
    tier = "REFUTED" if doubted or hidden else "CONDITIONAL_CHECKED"
    return Finding("R05", verdict, tier, frozenset(hidden), frozenset(doubted), frozenset(), CLUES, 0)


def world(rng, wrong=0.3, cases=90):
    """Doubted verdicts are wrong at the given rate; supported ones never are."""
    sigs = [
        gate.signature(finding(v, d))
        for v in ("SATISFIED", "VIOLATION")
        for d in ((), ("complete:O_Created",))
    ]
    cells = []
    for c in range(cases):
        for s, sig in enumerate(sigs):
            truth = gate.LABELS.index(sig[1])
            for _ in range(20):
                y = 1 - truth if not sig[2] and rng.random() < wrong else truth
                cells.append((s, c, y, 0, 1))
    return sigs, np.array(cells)


def learned(wrong, budget=0.02):
    sigs, cells = world(random.Random(5), wrong)
    columns = gate.columns(sigs)
    x = gate.matrix(sigs, columns)
    verdict = np.array([gate.LABELS.index(s[1]) for s in sigs])
    plan = gate.Plan([0], {"whole": [[0]], "limited": [[0]]})
    got = gate.learn(x, verdict, cells, np.arange(90) % gate.PARTS, plan, (budget,))
    return gate.Gate(columns, got.weights, got.cuts, budget)


def test_a_verdict_that_is_often_wrong_is_not_concluded():
    g = learned(wrong=0.3)
    assert g.level(finding(), False)[0] == gate.CONCLUDED
    level, statement, p = g.level(finding(doubted=("complete:O_Created",)), False)
    assert level != gate.CONCLUDED and (p is None or p < 0.98)


def test_a_doubt_that_never_matters_is_released():
    g = learned(wrong=0.0)
    assert g.level(finding(doubted=("complete:O_Created",)), False)[:2] == ("CONCLUDED", "SATISFIED")


def test_an_undecided_verdict_is_never_concluded():
    level, statement, _ = learned(wrong=0.0).level(finding("UNKNOWN"), True)
    assert level in (gate.LEANING, gate.OPEN)


def test_the_cut_holds_the_risk_and_gives_up_when_it_cannot():
    rng = np.random.default_rng(1)
    score = rng.random(4000)
    wrong = rng.random(4000) > score  # risk falls as the score rises
    case = np.arange(4000) % 80
    t = gate.cut(score, wrong, np.ones(4000), case, 0.1)
    assert wrong[score >= t].mean() <= 0.1 and (score >= t).sum() > 200
    assert gate.cut(score, np.ones(4000, bool), np.ones(4000), case, 0.1) == float("inf")
    assert gate.cut(score[:0], wrong[:0], score[:0], case[:0], 0.1) == float("inf")


def test_equal_scores_are_released_together():
    score = np.array([0.9] * 10 + [0.8] * 100)
    wrong = np.array([False] * 10 + [False] * 50 + [True] * 50)
    assert gate.cut(score, wrong, np.ones(110), np.arange(110) % 11, 0.05) == 0.9


def test_saving_and_loading_changes_no_probability():
    g = learned(wrong=0.3)
    again = gate.load(json.dumps(g.dump()))
    f = finding(doubted=("complete:O_Created",))
    assert again.probability(f) == g.probability(f) and again.cuts == g.cuts
    assert sum(g.probability(f).values()) == pytest.approx(1)


def test_random_damage_is_repeatable_and_leaves_the_source_alone():
    rows = loan()
    before = json.dumps(rows, default=str)
    copies = [noise.corrupt(rows, random.Random(i)) for i in range(300)]
    assert json.dumps(rows, default=str) == before
    assert copies[7] == noise.corrupt(rows, random.Random(7))
    assert sum(c != rows for c in copies) > 250
    assert all(c == controls.visible(c) for c in copies)


@pytest.mark.parametrize("edit", noise.EDIT)
def test_every_edit_survives_small_and_empty_material(edit):
    for rows in (loan()[:3], [r for r in loan() if not r[ACT].startswith("O_")], loan()):
        out = edit(rows, random.Random(3))
        assert isinstance(out, list) and all(ACT in r and TIME in r for r in out)
    assert any(r[ACT] == CREATE for r in loan())


def test_the_packaged_baseline_is_the_published_v89_model():
    path = Path(gate.__file__).with_name("release.json")
    assert sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == (
        "6cc0edc411edba35542e2b3b8d84dfe951d475b1b251a3f495464de8f3dd8d5b"
    )
    assert gate.released().budget == gate.BUDGET
