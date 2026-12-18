"""Only this runner can publish benchmark directories. Never overwrite a previous run."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from v5.graph import Graph, key, sha

from . import VERSION, release, report
from .benchmark import evaluate
from .controls import visible
from .links import benchmark
from .publication import publish

VOLATILE = {"telemetry.json", "resources.csv"}
EXPECTED = VOLATILE | {
    "ledger.jsonl",
    "metrics.json",
    "links.json",
    "metrics.csv",
    "by_rule.csv",
    "paired.csv",
    "ranking.csv",
    "costs.csv",
    "REPORT.md",
}


def hashes(folder):
    out = {}
    for p in folder.iterdir():
        if not p.is_file() or p.is_symlink():
            raise ValueError("Unexpected output path")
        if p.name != "manifest.json":
            out[p.name] = sha(p.read_bytes())
    return out


def inspect(folder, pin, split):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("No saved run")
    recorded = json.loads((folder / "manifest.json").read_bytes())
    if (
        recorded.get("lock") != pin
        or recorded.get("split") != split
        or set(recorded.get("files", {})) != EXPECTED
        or recorded.get("files") != hashes(folder)
    ):
        raise ValueError("Results or source changed")
    return recorded


def build(dest, split, pin, workers, confirmed, verify):
    logs, sample = release.load(split, confirmed)
    clean = [Graph.build(visible(rows), sample["source"]) for rows in logs.values()]
    if {g.case for g in clean} != set(logs):
        raise ValueError("Case ID drift")
    links = benchmark(clean, sample["source"])
    bench = evaluate(logs, dest, workers, smoke=split == "smoke")
    report.render(dest, bench, links)
    if not verify:
        stats = report.telemetry(logs)
        report.write(dest / "telemetry.json", stats)
        report.table(dest / "resources.csv", report.resources(stats))
    release.check(pin)
    manifest = {
        "version": VERSION,
        "lock": pin,
        "split": split,
        "sample": sample,
        "cohort_sha256": key(sorted(logs)),
        "scenarios": len(bench["scenarios"]),
        "unique_views": bench["unique_views"],
        "events": bench["events"],
        "files": hashes(dest),
    }
    report.write(dest / "manifest.json", manifest)
    return manifest


def run(split, pin, workers, confirmed=False, verify=False, target=None):
    if split not in ("dev", "smoke", "heldout") or confirmed != (split == "heldout"):
        raise ValueError("Explicit opt-in required")
    if target is not None and split != "smoke":
        raise ValueError("Nonstandard experiment path")
    if not 1 <= workers <= 8:
        raise ValueError("Expected 1 to 8 workers")
    release.check(pin)
    dest = Path(target) if target is not None else release.BASE / split
    if verify:
        saved = inspect(dest, pin, split)
        with TemporaryDirectory() as temp:
            actual = build(Path(temp), split, pin, workers, confirmed, True)
        expected = saved | {
            "files": {k: v for k, v in saved["files"].items() if k not in VOLATILE}
        }
        if actual != expected or inspect(dest, pin, split) != saved:
            raise ValueError("Replay differs from published experiment")
    else:
        with publish(dest) as work:
            build(work, split, pin, workers, confirmed, False)
        saved = inspect(dest, pin, split)
    return {
        "output": str(dest),
        "verified": verify,
        "sample": saved["sample"],
        "scenarios": saved["scenarios"],
        "views": saved["unique_views"],
        "manifest_sha256": sha((dest / "manifest.json").read_bytes()),
    }
