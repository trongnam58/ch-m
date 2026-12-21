"""Receipt over the full experimental tooling. No D4 input is selectable."""

import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from platform import python_version

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "v84" / "release.lock.json"
DEPS = ("numpy", "scipy", "pandas", "pyarrow", "networkx", "pytest", "matplotlib")


def snapshot():
    from .__main__ import BASE, fingerprint

    files = {
        ROOT / n
        for n in ("Run-V84.ps1", "V8.4.md", "research/bpic83/analysis.lock.json")
    }
    for folder in ("v84", "research/bpic84_forms", "research/bpic84_guide"):
        files.update(
            p
            for p in (ROOT / folder).rglob("*")
            if p.is_file()
            and (
                p.suffix in {".py", ".json", ".txt", ".md"}
                or p.name == ".gitattributes"
            )
            and p != PIN
            and "__pycache__" not in p.parts
        )
    return {
        "version": "8.4.1",
        "base": BASE,
        "engine": fingerprint(),
        "python": python_version(),
        "dependencies": {d: version(d) for d in DEPS},
        "files": {
            p.relative_to(ROOT).as_posix(): hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for p in sorted(files)
        },
    }


def content():
    return (json.dumps(snapshot(), sort_keys=True, indent=2) + "\n").encode()


def verify(expected=None):
    raw = PIN.read_bytes().replace(b"\r\n", b"\n")
    h = hashlib.sha256(raw).hexdigest()
    if raw != content() or (expected is not None and expected != h):
        raise ValueError("BPIC84 source, environment or receipt mismatch")
    return h


def ready(expected=None):
    from research.bpic84_forms import bpic

    from .__main__ import verify as baseline

    baseline()
    h = verify(expected)
    inputs = sum(1 for _ in bpic.link_inputs())
    return {
        "lock_sha256": h,
        "development_inputs": inputs,
        "heldout_read": False,
        "technical": "PASS",
        "independent_validation": "not assessed",
        "status": "development only",
    }
