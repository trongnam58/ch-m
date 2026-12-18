from pathlib import Path

import pytest

from v52.publication import publish


def test_transient_access_denied_retries_only_commit(tmp_path, monkeypatch):
    original = Path.rename
    attempts = []

    def windows_lock(self, destination):
        attempts.append(self)
        if len(attempts) == 1:
            raise PermissionError("temporarily in use")
        return original(self, destination)

    monkeypatch.setattr(Path, "rename", windows_lock)
    target = tmp_path / "final"
    with publish(target) as folder:
        (folder / "data").write_bytes(b"once")
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert (target / "data").read_bytes() == b"once"


def test_racing_writer_and_failed_generation(tmp_path, monkeypatch):
    target = tmp_path / "results"
    with pytest.raises(RuntimeError), publish(target):
        raise RuntimeError("incomplete")
    assert not target.exists()

    def competing_run(self, destination):
        destination.mkdir()
        (destination / "other").write_bytes(b"original")
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "rename", competing_run)
    with pytest.raises(FileExistsError), publish(target) as dest:
        (dest / "mine").write_bytes(b"new")
    assert (
        not (target / "mine").exists()
        and (target / "other").read_bytes() == b"original"
    )


def test_permanent_access_denied_propagates(tmp_path, monkeypatch):
    def unavailable(self, destination):
        raise PermissionError("permanent")

    monkeypatch.setattr(Path, "rename", unavailable)
    monkeypatch.setattr("time.sleep", lambda *_: None)
    with pytest.raises(PermissionError), publish(tmp_path / "result"):
        pass
    assert not (tmp_path / "result").exists()
