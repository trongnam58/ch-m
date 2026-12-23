"""The attacker model on messages whose worth is known."""

import numpy as np

from v90.core.cohort import fold

from .. import breach, leak


def heard(told, happened, n=200):
    """`told(i)`: message, `happened(i)`: did the hidden event occur?"""
    cases = [f"{i:08x}{i * 2654435761 % 2**32:08x}" for i in range(n)]
    assert len({fold(c) for c in cases}) > 1
    said = [{"R05": told(i)} for i in range(n)]
    known = {"one": 1.0, "role|VT1": 1.0}
    return [
        leak.Heard(c, "clean", "VT1", known, s, {"X": happened(i)})
        for i, (c, s) in enumerate(zip(cases, said, strict=True))
    ]


def coin(i):
    return bool(np.random.default_rng(i).integers(2))


def test_a_message_everyone_can_predict_is_worth_nothing():
    some = heard(lambda i: breach.CLEAR, coin)
    assert leak._bits(some, ["R05"], lambda m: m)[0] < 0.05
    assert abs(leak._attack(some, ["R05"], lambda m: m)["X"]["gain"][0]) < 0.05


def test_a_message_that_is_the_hidden_event_is_worth_one_bit():
    some = heard(lambda i: breach.FOUND if coin(i) else breach.CLEAR, coin)
    assert 0.9 < leak._bits(some, ["R05"], lambda m: m)[0] < 1.2
    assert leak._attack(some, ["R05"], lambda m: m)["X"]["gain"][0] > 0.3


def test_the_quiet_mode_hides_whether_the_checker_was_silent():
    some = heard(lambda i: breach.SILENT if coin(i) else breach.CLEAR, coin)
    assert leak._bits(some, ["R05"], lambda m: m)[0] > 0.9
    assert leak._bits(some, ["R05"], breach.hushed)[0] < 0.05


def test_a_second_rule_that_repeats_the_first_costs_nothing():
    some = [
        h._replace(said={**h.said, "R07": h.said["R05"]})
        for h in heard(lambda i: breach.FOUND if coin(i) else breach.CLEAR, coin)
    ]
    one, two = (leak._bits(some, rules, lambda m: m)[0] for rules in (["R05"], ["R05", "R07"]))
    assert two - one < 0.1
