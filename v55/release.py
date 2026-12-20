"""Release verification, paired baseline and no implicit access to reserved cases."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from v5.graph import ROOT, sha
from v52.publication import publish, unused
from v52.report import write
from v54 import release as frozen

from . import controls, engine, faults, planner, ranking, report

HOME = Path(__file__).resolve().parent
LOCK = HOME / "lock.json"
PLAN = json.loads((HOME / "protocol.json").read_bytes())
BASE = ROOT / "results/loan/workflow_v55"
STUDY = ROOT / "results/loan/BPIC55"
PIN = "759dee274a1b3483ba57a9241dc4781ad046eaa9c8794ad88cb76e1cd4eb73d3"
FILES = {
    "decisions.jsonl",
    "queue.jsonl",
    "queue.html",
    "lookups.csv",
    "scores.csv",
    "by_rule.csv",
    "risk.csv",
    "summary.csv",
    "paired.json",
    "sensitivity.csv",
    "documents.csv",
    "budget.csv",
    "mapping.json",
    "evidence.json",
    "neural.json",
    "REPORT.md",
    "counterexamples.json",
}


def sources():
    paths = [ROOT / "V5.5.md", ROOT / "Run-V55.ps1"]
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


def manifest(folder, split):
    digest = sha((folder / "manifest.json").read_bytes())
    if split != "heldout" and PLAN["manifests"].get(split) != digest:
        raise ValueError("Changed baseline manifest")
    return digest, frozen.inspect(folder, split, PIN)


def check(pin):
    if (
        not pin
        or LOCK.is_symlink()
        or sha(LOCK.read_bytes().replace(b"\r\n", b"\n")) != pin
        or sources() != json.loads(LOCK.read_bytes())
    ):
        raise ValueError("Invalid v5.5 lock")
    if (
        PLAN != json.loads((HOME / "protocol.json").read_bytes())
        or PLAN["version"] != "5.5"
        or PLAN["baseline"] != PIN
        or PLAN["cost"] != planner.COST
        or PLAN["cohort"] != frozen.PLAN["cohort"]
        or PLAN["seeds"] != list(faults.SEEDS)
        or PLAN["rates"] != list(faults.RATES)
        or PLAN["challenge"] != sorted(faults.DOCUMENTS)
        or PLAN["bootstrap"]["draws"] != engine.DRAWS
        or PLAN["bootstrap"]["seed"] != engine.SEED
    ):
        raise ValueError("Protocol drift")
    status = frozen.check(PIN)
    if BASE.is_symlink() or BASE.resolve().parent != (ROOT / "results/loan").resolve():
        raise ValueError("Invalid results location")
    for split in ("dev", "smoke"):
        manifest(frozen.BASE / split, split)
    return {
        **status,
        "version": "5.5",
        "lock": pin,
        "v54_official_output_exists": status["official_output_exists"],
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
    digest, meta = manifest(baseline, split)
    if (
        stamp.get("files") != files
        or stamp.get("lock") != pin
        or stamp.get("version") != "5.5"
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
    fixtures = controls.run()
    baseline = frozen.BASE / split
    legacy = frozen.frozen.BASE / split
    if split == "heldout":
        baseline = dest / "baseline"
        baseline.mkdir()
        frozen.build(baseline, split, PIN, workers, True)
        legacy = baseline / "baseline"
    digest, meta = manifest(baseline, split)
    logs, sample = frozen.release.load(split, confirmed)
    if sample != meta["sample"]:
        raise ValueError("Different cohorts")
    outcome = engine.run(dest, logs, split, legacy, workers)
    if outcome[1]["scenarios"] != PLAN["smoke" if split == "smoke" else "scenarios"]:
        raise ValueError("Missing scenarios")
    neural = (
        ranking.evaluate(logs, split="dev")
        if split == "dev"
        else {"enabled": False, "reason": "Dev only"}
    )
    report.render(dest, split, outcome, neural, fixtures)
    if manifest(baseline, split)[0] != digest:
        raise ValueError("Baseline changed during evaluation")
    check(pin)
    stamp = {
        "version": "5.5",
        "split": split,
        "sample": sample,
        "lock": pin,
        "baseline_manifest": digest,
        **outcome[1],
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
            status["v52_official_output_exists"]
            or status["v53_official_output_exists"]
            or status["v54_official_output_exists"]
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
