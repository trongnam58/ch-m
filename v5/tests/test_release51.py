"""Verification must fail closed on a modified release or dev artifact."""

import json

import pytest

from v5 import release
from v5.graph import sha


def test_source_inventory_and_external_pin(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    for rel in ("v5/unit.py", *release.SHARED):
        path = tmp_path / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"x\n")
    lock = tmp_path / "v5/lock.json"
    raw = json.dumps(release.inputs(), sort_keys=True).encode()
    lock.write_bytes(raw)
    pin = sha(raw)
    assert release.check(pin) == pin
    with pytest.raises(ValueError):
        release.check("0" * 64)
    extra = tmp_path / "v5/shadow.py"
    extra.write_text("pass")
    with pytest.raises(ValueError):
        release.check(pin)
    extra.unlink()
    module = tmp_path / "v5/unit.py"
    module.write_bytes(b"x\r\n")
    assert release.check(pin) == pin
    module.write_bytes(b"y\n")
    with pytest.raises(ValueError):
        release.check(pin)
    lock.write_bytes(b"{}")
    with pytest.raises(ValueError):
        release.check(pin)


def test_reference_content_verification(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    ref = tmp_path / "sample.txt"
    ref.write_bytes(b"dev")
    release.verify_files({"sample.txt": sha(b"dev")})
    with pytest.raises(ValueError):
        release.verify_files({"sample.txt": sha(b"changed")})
    with pytest.raises(ValueError):
        release.verify_files({"../outside": sha(b"dev")})
