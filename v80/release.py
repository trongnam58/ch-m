"""Versioned, offline-first release. This module never chooses a protected split by default."""

import csv
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from v5.graph import ROOT, encode, sha
from v38.release import OFFICIAL
from v52.publication import publish, unused
from v52.release import load
from v55 import faults
from v55 import release as old

from . import VERSION, baseline, evaluation, links, presentation
from .baseline import HOME, PIN

PLAN = json.loads((HOME / "protocol.json").read_bytes())
BASE = ROOT / "results/loan/workflow_v80"
LOCK = HOME / "lock.json"
MODES = (
    "check",
    "smoke",
    "dev",
    "heldout",
    "external",
    "study",
    "adjudicate",
    "seal",
    "score",
    "feedback",
    "ask",
    "test",
)
SPLITS = ("smoke", "dev", "heldout", "external")


def boundary(mode, confirmed, external):
    if (
        mode not in (*MODES, *("verify-" + s for s in SPLITS))
        or (mode.removeprefix("verify-") == "heldout") != confirmed
        or (mode.removeprefix("verify-") == "external") != external
    ):
        raise ValueError("Only the chosen protected split may be explicitly confirmed")


def sources():
    files = [ROOT / "Run-V80.ps1", ROOT / "V8.0.md"]
    files.extend(
        p
        for p in HOME.rglob("*")
        if p.is_file()
        and p != LOCK
        and "__pycache__" not in p.parts
        and ".pytest_cache" not in p.parts
    )
    for version in ("v60", "v61", "v62", "v63", "v64", "v65"):
        files.extend((ROOT / version).glob("*.py"))
    files.extend(
        evaluation.D1.parent / v / "items.csv"
        for v in ("v66", "v67", "v68", "v69", "v70")
    )
    if any(p.is_symlink() or not p.resolve().is_relative_to(ROOT) for p in files):
        raise ValueError("Unexpected source path")
    return {
        p.relative_to(ROOT).as_posix(): sha(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in sorted(files)
    }


def verify_lock(pin):
    if (
        not pin
        or not LOCK.is_file()
        or LOCK.is_symlink()
        or sha(LOCK.read_bytes().replace(b"\r\n", b"\n")) != pin
        or json.loads(LOCK.read_bytes()) != sources()
    ):
        raise ValueError("v8.0 source or pin changed")
    if (
        PLAN["baseline"] != PIN
        or PLAN["version"] != VERSION
        or PLAN["rates"] != list(faults.RATES)
        or PLAN["seeds"] != list(faults.SEEDS)
        or PLAN != json.loads((HOME / "protocol.json").read_bytes())
    ):
        raise ValueError("Protocol changed")


def check(pin):
    verify_lock(pin)
    if BASE.is_symlink() or BASE.resolve() != BASE or not BASE.is_relative_to(ROOT):
        raise ValueError("Bad output root")
    status = baseline.isolated()
    if status["heldout_read"] or status["status"] != "PASS":
        raise ValueError("Legacy preflight failed")
    for split, digest in PLAN["manifests"].items():
        previous = old.BASE / split
        old.inspect(previous, split, PIN)
        if sha((previous / "manifest.json").read_bytes()) != digest:
            raise ValueError("Frozen baseline output drift")
    d1 = evaluation.audit_archive()
    return {
        "version": VERSION,
        "status": "PASS",
        "lock": pin,
        "v55": status["status"],
        "d1": d1["all"]["n"],
        "heldout_read": False,
        "official_file_present": OFFICIAL.is_file(),
        "official_output_exists": any(
            (p / "heldout").exists()
            for p in (
                BASE,
                old.BASE,
                old.frozen.BASE,
                old.frozen.frozen.BASE,
                old.frozen.release.BASE,
            )
        ),
    }


def write(path, obj):
    path.write_bytes((encode(obj) + "\n").encode())


def table(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def hashes(folder):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Invalid output directory")
    result = {}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(folder.resolve()):
            raise ValueError("Unexpected output link")
        if p.is_file() and p != folder / "manifest.json":
            result[p.relative_to(folder).as_posix()] = sha(p.read_bytes())
    return result


def seal(folder, split, pin, summary):
    stamp = {
        "split": split,
        "version": VERSION,
        "lock": pin,
        "summary": summary,
        "files": hashes(folder),
    }
    write(folder / "manifest.json", stamp)
    return stamp


def inspect(folder, split, pin):
    files = hashes(folder)
    stamp = json.loads((folder / "manifest.json").read_bytes())
    if (
        stamp["lock"] != pin
        or stamp["version"] != VERSION
        or stamp["split"] != split
        or stamp["files"] != files
    ):
        raise ValueError("Output drift")
    return stamp


def _count(rows):
    from .core import Case

    case = Case(rows)
    return Counter(
        (code, r["decision"], r["proof_status"])
        for code, r in case.findings(probe=False).items()
    )


def external_report(dest, workers, confirmed):
    if not confirmed:
        raise ValueError("Explicit external confirmation required")
    from v60.data import logs, select

    frame, meta = select(OFFICIAL, evaluation.PUBLIC, "external")
    if (
        meta["cases"] != 30645
        or meta["events"] != 1168710
        or meta["reserved_excluded"] != 512
    ):
        raise ValueError("D2 population changed")
    counts = Counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        # Bound the number of in-flight applications on Windows.
        from itertools import islice

        source = iter(logs(frame))
        while batch := list(islice(source, 256)):
            for part in pool.map(_count, batch, chunksize=8):
                counts.update(part)
    if sum(counts.values()) != 22 * meta["cases"]:
        raise ValueError("Incomplete D2 run")
    table(
        dest / "external.csv",
        [
            {"rule": k, "status": s, "proof": p, "pairs": n}
            for (k, s, p), n in sorted(counts.items())
        ],
    )
    return {"sample": meta, "pairs": sum(counts.values()), "legal_verdict": None}


def build(dest, split, workers, confirmed=False, external=False):
    boundary(split, confirmed, external)
    if split not in SPLITS:
        raise ValueError("Not a split")
    if split == "external":
        return external_report(dest, workers, external)
    base = old.BASE / split
    legacy = old.frozen.frozen.BASE / split
    if confirmed:
        base = dest / "baseline"
        baseline.isolated("heldout", workers, confirmed=True, output=base)
        legacy = base / "baseline/baseline"
    ref = old.inspect(base, split, PIN)
    logs, sample = load(split, confirmed)
    if sample != ref["sample"]:
        raise ValueError("Cohort drift")
    packets, stats, rules, methods = evaluation.cohort(logs, base, legacy, workers)
    if set(PLAN["methods"]) != {m["method"] for m in methods}:
        raise ValueError("Missing comparator")
    edges = links.experiment(logs)
    table(dest / "methods.csv", methods)
    table(dest / "rules.csv", rules)
    write(dest / "edges.json", edges)
    write(dest / "d1.json", evaluation.audit_archive())
    (dest / "findings.jsonl").write_bytes(
        b"".join((encode(r) + "\n").encode() for r in packets)
    )
    (dest / "dashboard.html").write_bytes(
        presentation.dashboard(packets, split).encode()
    )
    scores, docs, views = evaluation.stress(logs, split, base, legacy, workers)
    if views != ref["views"]:
        raise ValueError("Different stress views")
    table(dest / "stress.csv", scores)
    table(dest / "documents.csv", docs)
    challenge = {
        "both_resolved": sum(int(r["both_resolved"]) for r in docs),
        "attempts": sum(
            int(r["tested"]) for r in docs if r["scenario"].startswith("F17/")
        ),
    }
    (dest / "REPORT.md").write_bytes(
        presentation.report(split, stats, methods, edges, challenge).encode()
    )
    old.inspect(base, split, PIN)
    return {
        "sample": sample,
        "baseline": sha((base / "manifest.json").read_bytes()),
        "legal_verdict": None,
        "stats": stats,
        "scenarios": ref["scenarios"],
        "views": views,
        "documents": challenge,
    }


def run(mode, pin, workers, confirmed=False, external=False):
    boundary(mode, confirmed, external)
    split = mode.removeprefix("verify-")
    if split not in SPLITS or type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("Invalid experiment")
    status = check(pin)
    folder = BASE / split
    verify = mode != split
    if verify:
        expected = inspect(folder, split, pin)
        context = TemporaryDirectory()
    else:
        unused(folder)
        if confirmed and status["official_output_exists"]:
            raise ValueError("The reserved cohort was already used")
        context = publish(folder)
    with context as tmp:
        stage = Path(tmp)
        summary = build(stage, split, workers, confirmed, external)
        verify_lock(pin)
        stamp = seal(stage, split, pin, summary)
        if verify and expected != stamp:
            raise ValueError("Replay mismatch")
    if inspect(folder, split, pin) != stamp:
        raise ValueError("Manifest mismatch")
    return {
        "split": split,
        "output": str(folder),
        "verified": verify,
        "summary": summary,
        "digest": sha((folder / "manifest.json").read_bytes()),
    }
