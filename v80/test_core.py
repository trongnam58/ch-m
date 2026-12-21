import pytest

from v5.graph import CASE, CREATE
from v52.controls import NO, UNK, YES
from v55.controls import cases, event
from v55.policy import AMOUNT, APP, assess

from .core import Case, minimal, monitor, suggestions


@pytest.mark.parametrize("code,name,rows,expected", list(cases()))
def test_parity(code, name, rows, expected):
    sample = Case(rows)
    assert sample.record == assess(rows)
    result = sample.findings()[code]
    assert result["decision"] == expected
    assert result["legal_verdict"] is None
    if expected == NO:
        assert result["proof_status"] == "stable_violation"
    if expected == YES:
        assert result["proof_status"] == "recorded_only"
    if expected == UNK:
        assert result["requests"]


def test_omission():
    app = event("app", APP, 1, **{AMOUNT: 200})
    rows = [app, event("c", "A_Concept", 2)]
    out = Case(rows).findings()
    assert out["R20"]["proof_status"] == "stable_satisfaction"
    assert out["R01"]["proof_status"] == "recorded_only"
    assert out["R01"]["alternative"]["insertions"] == 1
    assert out["R01"]["alternative"]["hypothetical"]
    assert not out["R20"]["alternative"]
    assert len(rows) == 2


def test_ambiguous_or_missing():
    app = event("app", APP, 1, **{AMOUNT: 200})
    assert not Case([app, app | {AMOUNT: 0}]).findings()["R20"]["proof"]
    assert not Case([app | {"EventID": None}]).findings()["R20"]["proof"]
    with pytest.raises(ValueError):
        Case([app, app | {CASE: "elsewhere"}])
    assert all(x["decision"] not in (YES, NO) for x in monitor([]).values())


def test_coverage_plan():
    a = minimal([[("A",), ("B", "C")], [("B",), ("A", "D")]], {"C"})
    assert a == [["B"], ["A", "D"]]
    assert minimal([[("A",), ("B",)]], {"A"}) == [[]]
    assert minimal([[]], set()) == []
    with pytest.raises(OverflowError):
        minimal([[("A",), ("B",)]], set(), limit=1)


def test_graph_candidates():
    rows = [event("a", CREATE, 1), event("b", CREATE, 5), event("q", "O_Created", 3)]
    c = Case(rows)
    r = suggestions(c.graph)
    assert len(r) == 1 and r[0]["ordered"] == [c.graph.origin("a").uid]
    assert r[0]["evidence"] is False
    assert c.record == assess(rows)
    assert (
        suggestions(Case(rows + [event("d", "O_Cancelled", 2, "a")]).graph)[0][
            "ordered"
        ]
        == []
    )
