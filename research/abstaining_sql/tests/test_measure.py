from types import SimpleNamespace

import numpy as np

from research.abstaining_sql import measure
from v90 import evaluate
from v90.base.gate import LABELS, SCORED
from v90.logic.assumptions import NO, YES


def signature(rule, said, satisfied=True):
    sight = SimpleNamespace(satisfied=satisfied, inactive=False)
    return (rule, *["damage"] * 7, sight, said)


def test_the_baseline_sees_the_rule_the_verdict_and_what_is_in_sight_only():
    names = measure.features(signature("R07", NO))
    assert not any("damage" in n for n in names)
    assert names != measure.features(signature("R07", NO, satisfied=False))
    x = measure.matrix([signature("R07", NO), signature("R07", YES), signature("R07", NO)])
    assert x.shape[0] == 3 and (x[0] != x[2]).nnz == 0 and (x[0] != x[1]).nnz > 0


def test_rules_with_the_same_labels_are_counted_once():
    found = measure.groups(frozenset({"R05", "R07", "R09", "R12", "R17"}))
    assert found["R05 and R09 once"] == {"R05", "R07", "R12", "R17"}
    assert found["R05 and R09 once, no R12"] == {"R05", "R07", "R17"}


def test_a_cell_counts_only_its_rules_and_its_scope():
    clean = evaluate.SCOPES["clean"][0]
    rows = SimpleNamespace(
        rule=np.array([SCORED.index(r) for r in ("R07", "R07", "R12", "R07")]),
        y=np.array([LABELS.index(v) for v in (YES, NO, NO, NO)]),
        family=np.array([0, 0, 0, 1]),
        weight=np.array([1, 2, 5, 7]),
    )
    says = np.full(4, LABELS.index(YES))
    got = measure.cell(rows, says, [clean, ("other",)], {"R07"}, "clean")
    assert (got["pairs"], got["concluded"], got["wrong"], got["missed"]) == (3, 3, 2, 2)


def test_tables_made_by_other_code_are_not_used(tmp_path, monkeypatch):
    path = tmp_path / "tables.pkl"
    path.write_bytes(measure.pickle.dumps(("old", 1, 2, 3, 4)))

    def rebuild():
        raise RuntimeError("rebuild")

    monkeypatch.setattr(measure.facts, "dev", rebuild)
    try:
        measure.tables(path)
    except RuntimeError as error:
        assert str(error) == "rebuild"
    else:
        raise AssertionError("the old file was used")
    path.write_bytes(measure.pickle.dumps((measure.output.code_digest(), 1, 2, 3, 4)))
    assert measure.tables(path).final == 4


def test_what_is_said_follows_the_measured_cells_and_no_case_judges_itself(monkeypatch):
    """Weights of zero and no cut: the baseline must repeat the SQL verdict, cell by cell."""
    said = [YES, NO, NO, YES]
    signatures = [signature("R07", v) for v in said]
    clean = evaluate.SCOPES["clean"][0]
    # signature, case, label, family, weight, other
    cells = np.array([[s, case, 0, 0, 1, s] for case in range(2) for s in (2, 0, 3, 1)])
    table = SimpleNamespace(
        signatures=signatures, cases=["a", "b"], families=[clean], versions=[cells, cells]
    )
    held_out, trained = [cells[cells[:, 1] == g] for g in range(2)], []

    def learn(x, verdict, free, seen, *_):
        trained.append(set(seen[:, 1]))
        cuts = {evaluate.situation(limited, v): 0.0 for limited in (False, True) for v in LABELS}
        return np.zeros((x.shape[1], len(LABELS))), {evaluate.BUDGET: cuts}

    monkeypatch.setattr(measure, "fold", {"a": 0, "b": 1}.get)
    monkeypatch.setattr(measure.evaluate, "_measured", lambda *_: held_out)
    monkeypatch.setattr(measure.gate, "learn", learn)
    monkeypatch.setattr(measure.facts, "broken", lambda *_: frozenset({"R07"}))
    monkeypatch.setattr(measure.facts, "masses", lambda *_: None)
    monkeypatch.setattr(measure.facts, "calibration", lambda *_: None)
    monkeypatch.setattr(measure.facts89, "parts", lambda *_: None)
    got = measure.abstaining(table, [None, None])
    want = [LABELS.index(said[s]) for g in held_out for s in g[:, 0]]
    assert list(got) == want and trained == [{1}, {0}]
    signatures[0] = signature("R07", YES, satisfied=False)
    silent = measure.in_sight(table, [None, None], np.array(want))
    assert [i for i, v in enumerate(silent) if v == evaluate.SILENT] == [1, 5]
