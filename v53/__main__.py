"""A separately pinned extension of v5.2. Only confirmed runs read official data."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.loan_v3 import common, d4
from v5.graph import ROOT, Graph, encode, key, sha
from v52 import links, release
from v52.controls import visible
from v52.experiment import hashes
from v52.publication import publish, unused
from v52.report import write
from v401 import CODES

from . import VERSION
from .benchmark import (
    BASE_PIN,
    DEV_MANIFEST,
    METHODS,
    PRIMARY,
    evaluate,
    saved_controls,
)
from .policy import FAMILY
from .report import render

HOME = ROOT / "v53"
BASE = ROOT / "results/loan/workflow_v53"
LOCK = HOME / "lock.json"
PLAN = json.loads((HOME / "protocol.json").read_bytes())
EXPECTED = {
    "REPORT.md",
    "metrics.csv",
    "by_rule.csv",
    "metrics.json",
    "review_costs.csv",
    "ledger.jsonl",
    "review.jsonl",
    "links.json",
    "ranking.csv",
    "paired.csv",
}


def inputs():
    files = [ROOT / "Run-V53.ps1", ROOT / "V5.3.md"]
    for p in HOME.rglob("*"):
        if p.is_symlink():
            raise ValueError("Unexpected release symlink")
        if p.is_file() and p != LOCK and "__pycache__" not in p.parts:
            files.append(p)
    if any(p.is_symlink() or not p.resolve().is_relative_to(ROOT) for p in files):
        raise ValueError("Source outside release")
    return {
        "version": VERSION,
        "sources_lf": {
            p.relative_to(ROOT).as_posix(): sha(p.read_bytes().replace(b"\r\n", b"\n"))
            for p in sorted(files)
        },
    }


def check(pin):
    if (
        not pin
        or sha(LOCK.read_bytes().replace(b"\r\n", b"\n")) != pin
        or json.loads(LOCK.read_bytes()) != inputs()
    ):
        raise ValueError("Invalid v5.3 source lock")
    release.check(BASE_PIN)
    if (
        PLAN != json.loads((HOME / "protocol.json").read_bytes())
        or PLAN["version"] != VERSION
        or PLAN["baseline"] != BASE_PIN
        or PLAN["dev_manifest"] != DEV_MANIFEST
        or PLAN["methods"] != list(METHODS)
        or PLAN["primary"] != PRIMARY
        or PLAN["families"] != FAMILY
        or tuple(FAMILY) != CODES
        or any(
            PLAN[k] != release.PLAN[k]
            for k in (
                "stress",
                "sampled",
                "bootstrap",
                "cohort",
                "channel",
                "retrieval",
                "upstream",
            )
        )
    ):
        raise ValueError("Protocol drift")
    # These historical v2 records are disjoint from the new sample.
    stamp = common.read(common.check_sha(release.cohort.FILE, PLAN["cohort"]))
    excluded = d4.source_exclusions(release.cohort.PACKETS)
    excluded.update(release.cohort.identifiers(release.DEV, release.DEV_SHA))
    if common.key(sorted(excluded)) != stamp["exclusion_digest"]:
        raise ValueError("Exclusion digest differs from commitment")
    return {
        "status": "PASS",
        "lock": pin,
        "past_exclusions": len(excluded),
        "official_file_present": release.v38.OFFICIAL.is_file(),
        "heldout_read": False,
        "official_output_exists": (BASE / "heldout").exists(),
        "v52_official_output_exists": (release.BASE / "heldout").exists(),
    }


def inspect(folder, split, pin):
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("No sealed v5.3 run")
    saved = json.loads((folder / "manifest.json").read_bytes())
    if (
        saved.get("version") != VERSION
        or saved.get("split") != split
        or saved.get("lock") != pin
        or set(saved.get("files", {})) != EXPECTED
        or hashes(folder) != saved["files"]
    ):
        raise ValueError("Changed experiment or wrong source lock")
    return saved


def build(dest, split, pin, workers, confirmed, fresh):
    saved = saved_controls() if split == "dev" and not fresh else None
    logs, sample = release.load(split, confirmed)
    bench, paired = evaluate(logs, dest, split, workers, saved)
    graphs = [Graph.build(visible(rows), sample["source"]) for rows in logs.values()]
    if {g.case for g in graphs} != set(logs):
        raise ValueError("Case mismatch")
    recovery = links.benchmark(graphs, sample["source"])
    render(dest, bench, paired, recovery)
    check(pin)
    manifest = {
        "version": VERSION,
        "lock": pin,
        "baseline": BASE_PIN,
        "split": split,
        "sample": sample,
        "cohort_sha256": key(sorted(logs)),
        "scenarios": len(bench["scenarios"]),
        "unique_views": bench["unique_views"],
        "events": bench["events"],
        "files": hashes(dest),
    }
    if set(manifest["files"]) != EXPECTED:
        raise ValueError("Incomplete experiment")
    write(dest / "manifest.json", manifest)
    return manifest


def run(split, pin, workers, confirmed=False, verify=False, fresh=False):
    if split not in ("dev", "smoke", "heldout") or confirmed != (split == "heldout"):
        raise ValueError("Reserved split requires explicit confirmation")
    if not 1 <= workers <= 8 or (fresh and split != "dev"):
        raise ValueError("Invalid run options")
    check(pin)
    dest = BASE / split
    if verify:
        expected = inspect(dest, split, pin)
        with TemporaryDirectory() as tmp:
            actual = build(Path(tmp), split, pin, workers, confirmed, fresh)
        if actual != expected or inspect(dest, split, pin) != expected:
            raise ValueError("Replay mismatch")
    else:
        unused(dest)
        with publish(dest) as folder:
            build(folder, split, pin, workers, confirmed, fresh)
        expected = inspect(dest, split, pin)
    return {
        "path": str(dest),
        "verified": verify,
        "sample": expected["sample"],
        "scenarios": expected["scenarios"],
        "views": expected["unique_views"],
        "controls": "pinned_v52" if split == "dev" and not fresh else "fresh",
        "manifest_sha256": sha((dest / "manifest.json").read_bytes()),
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=("check", "smoke", "dev", "heldout"), nargs="?", default="check"
    )
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--confirm-heldout", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--fresh-controls", action="store_true")
    args = parser.parse_args(argv)
    if args.mode == "check":
        if args.confirm_heldout or args.verify or args.fresh_controls:
            raise ValueError("Invalid options for check")
        status = check(args.lock_sha256)
        status["pinned_dev_views"] = len(saved_controls())
        return status
    return run(
        args.mode,
        args.lock_sha256,
        args.workers,
        args.confirm_heldout,
        args.verify,
        args.fresh_controls,
    )


if __name__ == "__main__":
    print(encode(main()))
