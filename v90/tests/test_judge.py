"""What may be said when evidence is withheld."""

import numpy as np

from v90.base.gate import CONCLUDED, LABELS, LEANING, OPEN, SCORED, situation
from v90.core.graph import ACT, catalog
from v90.logic import invariants
from v90.logic.assumptions import NO, OFF, UNK, YES, activities, roles

from .. import evaluate, facts, gate
from ..judge import CHAINS, Sight, judge, mend, sight, signature
from .conftest import flat_gate, loan

MODEL = invariants.mine([invariants.profile(loan())] * 6)


def found(rows, hidden, known):
    return judge(mend(rows, frozenset(hidden), known), MODEL)


def test_any_hidden_type_blinds_a_chain_rule():
    """v8.9 looked only at the two types of the rule and could call a broken chain satisfied."""
    assert CHAINS
    for code in CHAINS:
        assert not sight(code, frozenset({"W_Something else"}), frozenset()).satisfied
        assert sight(code, frozenset(), frozenset()).satisfied


def test_other_rules_need_only_the_types_they_read():
    for code in set(SCORED) - CHAINS:
        types = activities(code)
        assert sight(code, frozenset({"W_Something else"}), types).satisfied
        trigger, *_ = roles(catalog()[code])
        blind = sight(code, frozenset({trigger}), frozenset())
        assert not blind.satisfied and not blind.inactive


def test_an_untested_rule_is_not_called_satisfied_without_its_evidence():
    blind, seeing = Sight(False, False), Sight(True, True)
    shape = lambda code, verdict, s: (code, verdict, True, (), (), (), (), 0, s, verdict, ())  # noqa: E731
    for verdict in (YES, OFF):
        assert not gate.allowed(shape("R10", verdict, blind), frozenset({"R05"}))
        assert gate.allowed(shape("R05", verdict, blind), frozenset({"R05"}))
        assert gate.allowed(shape("R10", verdict, seeing), frozenset({"R05"}))
    assert gate.allowed(shape("R10", NO, blind), frozenset())
    assert gate.comforting(shape("R05", UNK, blind)) and gate.comforting(shape("R05", NO, seeing))
    assert not gate.comforting(shape("R05", YES, seeing))


def test_a_recorded_violation_is_seen_by_the_visible_verdict(known, rows):
    late = [r for r in rows if r[ACT] != "O_Accepted"]
    f = found(late, (), known)
    assert all(x.visible in (YES, NO, OFF, UNK) for x in f.values())
    assert len(signature(f["R05"])) == 11


def test_scalar_and_vector_statements_agree(world):
    """Service and evaluation must say the same about every finding."""
    table = facts.table(world, "noise")
    columns = gate.columns(table.signatures)
    weights = np.random.default_rng(0).normal(0, 1.5, (len(columns), 3))
    cuts = {f"{v}|{s}": c for v, c in (("whole", 0.6), ("limited", 0.75)) for s in ("decides", "inactive")}
    release = gate.Gate(columns, weights, {gate.BUDGET: cuts}, frozenset({"R21"}))
    x = gate.matrix(table.signatures, columns)
    from scipy.special import softmax

    p = softmax(x @ weights, axis=1)
    verdict = np.array([LABELS.index(s[1]) if s[1] in LABELS else 3 for s in table.signatures])
    free = np.array([gate.allowed(s, release.broken) for s in table.signatures])
    soothing = np.array([gate.comforting(s) for s in table.signatures])
    says = evaluate.spoken(p, verdict, cuts, free, soothing)
    names = {(CONCLUDED, v): i for i, v in enumerate(LABELS)}
    names |= {
        (LEANING, YES): evaluate.LEAN_YES,
        (LEANING, NO): evaluate.LEAN_NO,
        (OPEN, UNK): evaluate.SILENT,
    }
    where, seen = {s: i for i, s in enumerate(table.signatures)}, set()
    for v in facts.views(world.base, "noise", sorted(world.base.clean)):
        for f in found(v.rows, (), world.known[v.case][0]).values():
            if f.rule in SCORED and (i := where.get(signature(f))) is not None:
                for limited in (False, True):
                    level, statement, _ = release.level(f, limited)
                    assert names[level, statement] == says[int(limited), i]
                seen.add(i)
    assert len(seen) > 20 and situation(True, OFF) in cuts


def test_the_release_model_survives_saving():
    g = flat_gate(0.3, {"R05"})
    import json

    again = gate.load(json.dumps(g.dump()))
    assert again.broken == {"R05"} and again.all_cuts == g.all_cuts and again.columns == g.columns
