from v84.benchmark import METHODS, families, references, sequence, stress


def test_stress():
    out = stress()
    assert out["families"] >= 6
    for name in ("strict", "history"):
        assert out["methods"][name]["secret_lost"] == 0
        assert out["methods"][name]["wrong_status"] == 0
    assert out["methods"]["alternative"]["secret_lost"] > 0
    assert out["methods"]["label_only"]["secret_lost"] > 0
    assert out["methods"]["history"]["exact"] > 0
    assert out["methods"]["history"]["denied"] > 0
    assert set(out["methods"]) == set(METHODS)


def test_two_requests():
    f = next(f for f in families() if f.name == "composition")
    safe = sequence(f, "history")
    assert len(safe) == 4
    for transcript in safe:
        assert transcript[0]["kind"] == "status"
        assert transcript[1]["kind"] == "withheld"
    assert all(t[0]["kind"] == "withheld" for t in sequence(f, "strict"))
    assert all(t[1]["kind"] == "exact" for t in sequence(f, "alternative"))


def test_references_are_active():
    s = references()
    assert s["kg"] == s["sql"] == s["n"] > s["flat"]


def test_refusal_uniform_when_existence_changes():
    f = next(f for f in families() if f.name == "hidden_obligation")
    unsafe = sequence(f, "alternative")
    assert {t[0]["kind"] for t in unsafe} == {"status", "exact"}
    for t in sequence(f, "strict"):
        assert t[0]["kind"] == "status"
