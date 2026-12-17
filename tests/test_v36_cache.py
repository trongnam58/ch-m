"""Cache writers must have exclusive scratch files even on Windows."""

import os

import pandas as pd

from src.preprocessing import extract_process_schema as schema


def test_overlapping_cache_publications(tmp_path, monkeypatch):
    cache = tmp_path / "dev.parquet"
    initial = pd.DataFrame({"n": [1]})
    other = pd.DataFrame({"n": [2]})
    publish = os.replace
    paths = []

    def interleave(tmp, destination):
        paths.append(tmp)
        if len(paths) == 1:
            schema._write_cache(other, cache)
            pd.testing.assert_frame_equal(pd.read_parquet(cache), other)
        publish(tmp, destination)

    monkeypatch.setattr(schema.os, "replace", interleave)
    schema._write_cache(initial, cache)
    assert len(set(paths)) == 2
    pd.testing.assert_frame_equal(pd.read_parquet(cache), initial)
    assert list(tmp_path.iterdir()) == [cache]


def test_replace_failure_preserves_previous_cache(tmp_path, monkeypatch):
    target = tmp_path / "events.parquet"
    target.write_bytes(b"original")

    def locked(*args):
        raise PermissionError("busy")

    monkeypatch.setattr(schema.os, "replace", locked)
    schema._write_cache(pd.DataFrame({"n": [1]}), target)
    assert target.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [target]
