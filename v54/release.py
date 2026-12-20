"""Separate v5.4 locks, immutable results and an explicit official boundary."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from v5.graph import ROOT, sha
from v52 import release
from v52.publication import publish, unused
from v52.report import write
from v53 import __main__ as frozen

from . import engine, ranking, report
from .budget import BUDGET, METHODS

HOME = Path(__file__).resolve().parent
LOCK = HOME / "lock.json"
BASE = ROOT / "results/loan/workflow_v54"
STUDY = ROOT / "results/loan/BPIC54"
PLAN = json.loads((HOME / "protocol.json").read_bytes())
FILES = {
    "queue.jsonl",
    "queue.html",
    "lookups.csv",
    "scores.csv",
    "by_rule.csv",
    "budget.csv",
    "neural.json",
    "REPORT.md",
}


def sources():
    paths = [ROOT / "V5.4.md", ROOT / "Run-V54.ps1"]
    for p in HOME.rglob("*"):
        if p.is_symlink():
            raise ValueError("Unexpected source symlink")
        if (
            p.is_file()
            and p != LOCK
            and "__pycache__" not in p.parts
            and ".pytest_cache" not in p.parts
        ):
            paths.append(p)
    if any(p.is_symlink() or not p.resolve().is_relative_to(ROOT) for p in paths):
        raise ValueError("Source outside release")
    return {
        p.relative_to(ROOT).as_posix(): sha(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in sorted(paths)
    }


def check(pin):
    if (
        not pin
        or LOCK.is_symlink()
        or sha(LOCK.read_bytes().replace(b"\r\n", b"\n")) != pin
        or sources() != json.loads(LOCK.read_bytes())
    ):
        raise ValueError("Invalid v5.4 source lock")
    if (
        PLAN != json.loads((HOME / "protocol.json").read_bytes())
        or PLAN["baseline"] != engine.PIN
        or PLAN["manifests"] != engine.MANIFESTS
        or PLAN["budgets"] != list(BUDGET)
        or PLAN["methods"] != list(METHODS)
        or PLAN["cohort"] != release.PLAN["cohort"]
        or PLAN["stress"] != release.PLAN["stress"]
    ):
        raise ValueError("Incoherent protocol")
    status = frozen.check(engine.PIN)
    if BASE.is_symlink() or BASE.resolve().parent != (ROOT / "results/loan").resolve():
        raise ValueError("Invalid results location")
    for split in engine.MANIFESTS:
        engine.manifest(frozen.BASE / split, split)
    return {
        **status,
        "version": "5.4",
        "lock": pin,
        "v53_official_output_exists": status["official_output_exists"],
        "official_output_exists": (BASE / "heldout").exists(),
    }


def hashes(folder, split):
    expected = FILES | ({"baseline"} if split == "heldout" else set())
    if (
        not folder.is_dir()
        or folder.is_symlink()
        or {p.name for p in folder.iterdir()} - {"manifest.json"} != expected
        or any(p.is_symlink() for p in folder.iterdir())
    ):
        raise ValueError("Unexpected output paths")
    return {name: sha((folder / name).read_bytes()) for name in sorted(FILES)}


def inspect(folder, split, pin):
    files = hashes(folder, split)
    stamp = json.loads((folder / "manifest.json").read_bytes())
    baseline = folder / "baseline" if split == "heldout" else frozen.BASE / split
    digest, meta = engine.manifest(baseline, split)
    if (
        stamp.get("files") != files
        or stamp.get("lock") != pin
        or stamp.get("version") != "5.4"
        or stamp.get("split") != split
        or stamp.get("baseline_manifest") != digest
        or stamp.get("sample") != meta["sample"]
    ):
        raise ValueError("Run or pin changed")
    return stamp


def boundary(split, confirmed):
    if split not in ("smoke", "dev", "heldout") or (split == "heldout") != confirmed:
        raise ValueError("Only confirmed heldout may read the official input")


def build(dest, split, pin, workers, confirmed):
    boundary(split, confirmed)
    baseline = frozen.BASE / split
    if split == "heldout":
        # Include the original nine-way comparison in a private staging area.
        baseline = dest / "baseline"
        baseline.mkdir()
        frozen.build(baseline, split, engine.PIN, workers, True, True)
    digest, meta = engine.manifest(baseline, split)
    logs, sample = release.load(split, confirmed)
    if sample != meta["sample"]:
        raise ValueError("Cohort mismatch")
    cache, scenarios, queue = engine.infer(logs, split, workers)
    counts = engine.write_queue(dest, queue)
    (dest / "queue.html").write_bytes(report.queue_html(queue, counts, split))
    labels = engine.targets(baseline, split, cache, scenarios)
    scores, budget = engine.score(dest, cache, scenarios, labels)
    mlp = {"enabled": False, "reason": "Dev-only comparison"}
    if split == "dev":
        mlp = ranking.evaluate(
            list(engine.neural_data(logs, cache, scenarios, labels)),
            split="dev",
            scenarios=list(scenarios),
        )
    report.render(dest, split, counts, scores, budget, mlp)
    check(pin)
    stamp = {
        "version": "5.4",
        "split": split,
        "sample": sample,
        "lock": pin,
        "baseline_manifest": digest,
        "scenarios": len(scenarios),
        "views": len(cache),
        "summary": counts,
        "files": hashes(dest, split),
    }
    write(dest / "manifest.json", stamp)
    return stamp


def run(split, pin, workers, confirmed=False, verify=False):
    boundary(split, confirmed)
    if not 1 <= workers <= 8:
        raise ValueError("One to eight workers")
    status = check(pin)
    folder = BASE / split
    if verify:
        expected = inspect(folder, split, pin)
        with TemporaryDirectory() as tmp:
            actual = build(Path(tmp), split, pin, workers, confirmed)
        if actual != expected or inspect(folder, split, pin) != expected:
            raise ValueError("Replay mismatch")
    else:
        unused(folder)
        if confirmed and (
            status["v52_official_output_exists"] or status["v53_official_output_exists"]
        ):
            raise ValueError(
                "The same official cohort was already opened by a previous release"
            )
        with publish(folder) as stage:
            build(stage, split, pin, workers, confirmed)
        expected = inspect(folder, split, pin)
    return {
        "output": str(folder),
        "verified": verify,
        "summary": expected["summary"],
        "scenarios": expected["scenarios"],
        "views": expected["views"],
        "manifest_sha256": sha((folder / "manifest.json").read_bytes()),
    }
