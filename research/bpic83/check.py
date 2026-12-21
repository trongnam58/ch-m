"""Verify the supplemental analysis files against the published Git revision's lock."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]


def files():
    sources = [BASE / "Run-Study83.ps1", BASE / "BPIC83.md"]
    sources.extend(p for p in HERE.iterdir() if p.suffix in {".md", ".py", ".txt"})
    return {
        p.relative_to(BASE).as_posix(): hashlib.sha256(
            p.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for p in sorted(sources)
    }


def verify():
    expected = json.loads((HERE / "analysis.lock.json").read_bytes())
    actual = files()
    if actual != expected:
        changed = sorted(
            k
            for k in actual.keys() | expected.keys()
            if actual.get(k) != expected.get(k)
        )
        raise ValueError(
            f"Analysis files changed. Compare with the published revision: {changed}"
        )


if __name__ == "__main__":
    verify()
