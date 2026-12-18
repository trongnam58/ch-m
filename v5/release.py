"""Check source integrity separately from historical benchmarks and local data."""

import json

from . import VERSION
from .graph import ROOT, sha

SHARED = (
    "Run-V5.ps1",
    "V5.1.md",
    "configs/loan_workflow.json",
    "data/processed/loan_policy_2008_48.json",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-v36.txt",
    "requirements-v33.txt",
    "requirements-loan.txt",
    "requirements-loan-neural.txt",
)
V401 = "f521b7407ece08bf5d298d734ee077a2783302480982f915df88163cdeaad41a"
V50 = "b754a1e03cca009c3456574042545da2e71905427b3aa9ec1b3d4a62353c6b75"


def local(name):
    p = ROOT / name
    if p.is_symlink() or not p.resolve().is_relative_to(ROOT) or not p.is_file():
        raise ValueError("Missing or invalid release input: " + name)
    return p


def lf(name):
    return local(name).read_bytes().replace(b"\r\n", b"\n")


def inputs():
    paths = set(SHARED)
    for p in (ROOT / "v5").rglob("*"):
        if p.is_symlink():
            raise ValueError("Symlink in release")
        if p.suffix in {".py", ".json", ".html", ".cjs", ".md"}:
            paths.add(p.relative_to(ROOT).as_posix())
    paths.discard("v5/lock.json")
    return {
        "version": VERSION,
        "v401": V401,
        "v50": V50,
        "sources_lf": {name: sha(lf(name)) for name in sorted(paths)},
    }


def check(pin):
    raw = lf("v5/lock.json")
    if not pin or sha(raw) != pin:
        raise ValueError("Expected the independently recorded v5.1 lock digest")
    if json.loads(raw) != inputs():
        raise ValueError("Release drift in v5.1 sources")
    return pin


def verify_files(record):
    for name, digest in record.items():
        if sha(local(name).read_bytes()) != digest:
            raise ValueError("Reference drift: " + name)
