"""Optional adapters, never part of the offline symbolic verdict path."""

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import local

import pandas as pd
import pm4py
import pyarrow as pa
import pyarrow.parquet as pq

from src.evaluation import real_llm_client as legacy
from src.loan_v3 import common

TruncatedResponseError = legacy.TruncatedResponseError
__all__ = ["RealLLMClient", "TruncatedResponseError", "load_bpic2017_dataframe", "time"]


def load_bpic2017_dataframe(
    xes_path, parquet_cache_path=None, use_cache=True, **options
):
    path = Path(xes_path)
    fingerprint = common.digest(path)
    signature = common.key(
        "BPIC2017-xes-v37",
        fingerprint,
        pm4py.__version__,
        options,
        pa.__version__,
        pd.__version__,
    ).encode()
    cache = Path(parquet_cache_path) if parquet_cache_path is not None else None
    if cache and cache.resolve() == path.resolve():
        raise ValueError("Cache must be separate from XES source")
    if use_cache and cache and cache.is_file():
        try:
            with cache.open("rb") as f:
                data = pq.ParquetFile(f)
                if (data.schema_arrow.metadata or {}).get(b"v37_source") == signature:
                    result = data.read().to_pandas()
                    common.check_sha(path, fingerprint)
                    return result
        except (pa.ArrowInvalid, OSError):
            pass
    frame = pm4py.read_xes(str(path), **options)
    common.check_sha(path, fingerprint)
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pandas(frame, preserve_index=False)
        table = table.replace_schema_metadata(
            {**(table.schema.metadata or {}), b"v37_source": signature}
        )
        with NamedTemporaryFile(dir=cache.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            pq.write_table(table, tmp)
            os.replace(tmp, cache)
        finally:
            tmp.unlink(missing_ok=True)
    return frame


class RealLLMClient(legacy.RealLLMClient):
    """Separate SQLite file, independent keys and atomic upsert per response."""

    def __init__(self, *args, prompt_version="v37", required_fields=(), **kwargs):
        self.prompt_version = prompt_version
        self.required_fields = tuple(sorted(required_fields))
        self._active = local()
        super().__init__(*args, **kwargs)

    def _make_key(self, messages, temperature):
        key = common.key(
            "json-object",
            self.prompt_version,
            self.required_fields,
            self.base_url.rstrip("/"),
            self.model_name,
            self.max_completion_tokens,
            messages,
            temperature,
        )
        self._active.key = key
        return key

    def _valid(self, body):
        try:
            obj = json.loads(body)
            common.encode(obj)
            return (
                isinstance(obj, dict)
                and bool(obj)
                and all(k in obj for k in self.required_fields)
            )
        except (ValueError, TypeError):
            return False

    def _create(self, *args, **kwargs):
        response = super()._create(*args, **kwargs)
        choice = response.choices[0]
        if choice.finish_reason != "stop":
            raise TruncatedResponseError("Incomplete JSON completion")
        if not self._valid(choice.message.content):
            raise legacy.LLMCallError("Unexpected JSON response schema")
        return response

    def _load_cache(self):
        self.cache_path = self.cache_path.with_name(
            self.cache_path.name + ".v37.sqlite3"
        )
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.cache_path, timeout=15)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, body TEXT NOT NULL)"
            )
            return {
                k: v
                for k, v in db.execute("SELECT key,body FROM responses")
                if self._valid(v)
            }

    def _save_cache(self):
        key = self._active.key
        with self._cache_lock:
            body = self.cache[key]
        if not self._valid(body):
            raise ValueError("Refusing malformed cache entry")
        with closing(sqlite3.connect(self.cache_path, timeout=15)) as db, db:
            db.execute(
                "INSERT INTO responses VALUES(?,?) ON CONFLICT(key) DO UPDATE SET body=excluded.body",
                (key, body),
            )
