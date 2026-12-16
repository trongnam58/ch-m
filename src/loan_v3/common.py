"""Immutable local artifacts for BPIC2017 v3."""

import json
from hashlib import sha256
from pathlib import Path

from scripts.loan_benchmark import digest, dump, fresh, lines, read, write_rows

__all__ = [
    "BASE",
    "CONFIG",
    "PLAN",
    "ROOT",
    "check_sha",
    "digest",
    "dump",
    "encode",
    "fresh",
    "key",
    "lines",
    "read",
    "seal",
    "verify",
    "write_rows",
]
ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "configs/loan_v3_protocol.json"
CONFIG = read(PLAN)
BASE = ROOT / "results/loan/workflow_v3"


def encode(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def key(*values):
    return sha256(encode(values).encode()).hexdigest()


def check_sha(path, expected):
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"Unexpected input fingerprint for {path.name}")
    return path


def seal(folder, kind, **metadata):
    files = {f.name: digest(f) for f in folder.iterdir() if f.is_file()}
    dump(
        folder / "manifest.json",
        dict(kind=kind, protocol=key(CONFIG), files=files, **metadata),
    )


def verify(folder, kind, files):
    m = read(folder / "manifest.json")
    if (
        m.get("kind") != kind
        or m.get("protocol") != key(CONFIG)
        or set(m.get("files", {})) != set(files)
    ):
        raise ValueError(f"Invalid {kind} inventory or protocol")
    if {p.name for p in folder.iterdir()} != set(files) | {"manifest.json"}:
        raise ValueError(f"Unexpected {kind} files")
    for f in files:
        check_sha(folder / f, m["files"][f])
    return m
