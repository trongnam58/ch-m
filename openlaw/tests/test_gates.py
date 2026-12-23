"""Relearned models are used only when they are the published one, and only with this v9.0 code."""

import json
from dataclasses import replace

import pytest

from openlaw import gates
from v90.tests.conftest import flat_gate


def test_another_model_is_refused():
    a = flat_gate(0.9)
    assert gates.same(replace(a, weights=a.weights + 1e-9), a)
    assert not gates.same(replace(a, weights=a.weights + 1e-4), a)
    assert not gates.same(flat_gate(0.95), a)
    assert not gates.same(flat_gate(0.9, ("R07",)), a)


def test_saved_models_of_other_code_are_learned_again(tmp_path, monkeypatch):
    path, g = tmp_path / "gates.json", flat_gate(0.9)
    monkeypatch.setattr(gates, "learn", lambda *a: [g, g])
    assert len(gates.folds(None, g, path, 1)) == 2
    monkeypatch.setattr(gates, "learn", lambda *a: pytest.fail("should reuse the file"))
    assert gates.same(gates.folds(None, g, path, 1)[1], g)
    path.write_text(
        json.dumps({**json.loads(path.read_text(encoding="utf-8")), "code": "old"}), encoding="utf-8"
    )
    monkeypatch.setattr(gates, "learn", lambda *a: [])
    assert gates.folds(None, g, path, 1) == []
