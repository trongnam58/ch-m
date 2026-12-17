"""Reproducible source manifests, guarded D4 runs and independent replay."""

from argparse import Namespace

from src.loan_v3 import common, d4, experiment
from src.loan_v32.storage import fresh
from src.loan_v35 import dataset
from src.loan_v35 import release as frozen

from . import PROTOCOL, VERSION, controls, policy, screen

ROOT = common.ROOT
BASE = ROOT / "results/loan/workflow_v36"
LOCK = ROOT / "configs/loan_v36_lock.json"
OUTPUTS = (*frozen.OUTPUTS, "return_controls.jsonl")
PREVIOUS = (
    common.BASE,
    frozen.earlier.BASE,
    frozen.intermediate.BASE,
    frozen.legacy.BASE,
    frozen.previous.BASE,
    frozen.BASE,
    frozen.baseline.v2.DEFAULT_BUNDLE,
)


def sources():
    paths = set()
    for pattern in (
        "src/**/*.py",
        "scripts/**/*.py",
        "qa/**/*.py",
        "tests/**/*.py",
        "configs/loan_*.json",
        "data/processed/loan_*.json",
        "data/review/loan_rule_reference.json",
        "src/loan_vendor/LICENSE.GraphCompliance",
        "requirements*.txt",
        ".gitattributes",
        "pytest.ini",
    ):
        paths.update(ROOT.glob(pattern))
    paths.discard(LOCK)
    if any(p.is_symlink() or not p.resolve().is_relative_to(ROOT) for p in paths):
        raise ValueError("Source outside release tree")
    return {
        "version": VERSION,
        "baseline_v35": PROTOCOL["baseline_v35"],
        "sources_lf": {
            p.relative_to(ROOT).as_posix(): frozen.baseline.lf_digest(p)
            for p in sorted(paths)
        },
    }


def check(pin):
    if not pin or not LOCK.is_file() or frozen.baseline.lf_digest(LOCK) != pin:
        raise ValueError("Missing or incorrect external v3.6 SHA-256")
    frozen.check(PROTOCOL["baseline_v35"])
    if (
        common.read(LOCK) != sources()
        or common.read(ROOT / "configs/loan_v36_protocol.json") != PROTOCOL
    ):
        raise ValueError("v3.6 source or protocol differs from the frozen release")
    return pin


def separate(root):
    if any(root.resolve().is_relative_to(parent.resolve()) for parent in PREVIOUS):
        raise ValueError("Keep outputs outside baseline directories")


def split_folder(root, split):
    folder = root / split
    if folder.is_symlink() or folder.resolve().parent != root.resolve():
        raise ValueError("Split directory must stay inside the run root")
    for child in ("inputs", "results"):
        path = folder / child
        if path.is_symlink() or path.resolve().parent != folder.resolve():
            raise ValueError("Linked run artifacts are not allowed")
    return folder


def evaluate(items, design, ranks):
    # Reuse the complete v3.5 replay to preserve every paired D4 comparator.
    rows, baseline = frozen.evaluate(items, ranks, design)
    corrected, counts = controls.panel(items, rows)
    metrics = {
        "version": VERSION,
        "design": design,
        "unit": "application",
        "baseline_v35": baseline,
        "return_controls": counts,
        "neural_study": baseline["neural_study"],
        "legal_accuracy": "not assessed",
        "human_effect": "not assessed",
    }
    if design["split"] == "dev":
        metrics["fee_boundary"] = policy.boundary_check()
    return {
        "predictions.jsonl": rows,
        "return_controls.jsonl": corrected,
        "metrics.json": metrics,
        "rankings.json": ranks,
    }


def write(out, artifacts, lock):
    with fresh(out) as dest:
        for name, data in artifacts.items():
            writer = common.write_rows if name.endswith(".jsonl") else common.dump
            writer(dest / name, data)
        common.seal(
            dest,
            "d4-v36",
            source=lock,
            version=VERSION,
            study_protocol=common.key(PROTOCOL),
        )


def verify(out, artifacts, lock):
    meta = common.verify(out, "d4-v36", OUTPUTS)
    if (
        meta.get("source") != lock
        or meta.get("version") != VERSION
        or meta.get("study_protocol") != common.key(PROTOCOL)
    ):
        raise ValueError("Wrong v3.6 source or study protocol")
    for name, expected in artifacts.items():
        actual = (common.lines if name.endswith(".jsonl") else common.read)(out / name)
        if common.encode(actual) != common.encode(expected):
            raise ValueError(f"Replay differs for {name}")


def preflight(args, lock):
    baseline = frozen.execute(
        Namespace(
            command="preflight",
            split="dev",
            events=None,
            exclude_protocol=[],
            encoder=args.encoder,
            root=frozen.BASE,
            lock_sha256=PROTOCOL["baseline_v35"],
        )
    )
    if not baseline["saved_results_verified"]:
        raise ValueError("Reproduce frozen v3.5 dev first")
    audit = policy.audit(common.read(policy.KG))
    items, design = dataset.cohort(d4.DEV_LOG, "dev", [])
    ranks = experiment.rankings(args.encoder)
    results = evaluate(items, design, ranks)
    if common.encode(results["metrics.json"]["baseline_v35"]) != common.encode(
        common.read(frozen.BASE / "dev/results/metrics.json")
    ):
        raise ValueError("Unpaired D4 reference")
    path = split_folder(args.root, "dev")
    inputs = path / "inputs"
    out = path / "results"
    if inputs.exists() or out.exists():
        frozen.validate_inputs(inputs, items, design, lock)
    if out.exists():
        verify(out, results, lock)
    panel = screen.summary(screen.rows(screen.load(d4.DEV_LOG)))
    common.check_sha(d4.DEV_LOG, common.CONFIG["dev_sha256"])
    if {
        "applications": panel["applications"],
        "events": panel["events"],
        "active": panel["r12"]["active"],
        "different": panel["r12"]["changed_vs_any"],
    } != PROTOCOL["dev_checks"]:
        raise ValueError("Development screening has drifted")
    return {
        "status": "PASS",
        "version": VERSION,
        "source": lock,
        "applications": len(items),
        "paired_with_v35": True,
        "saved_results_verified": out.exists(),
        "legal_graph": audit,
        "screen_applications": panel["applications"],
        "r12": panel["r12"],
        "return_controls": results["metrics.json"]["return_controls"],
        "legal_accuracy": "not assessed",
        "human_effect": "not assessed",
    }


def execute(args):
    lock = check(args.lock_sha256)
    separate(args.root)
    if args.command == "preflight":
        return preflight(args, lock)
    if args.command not in ("prepare", "run", "verify") or args.split not in (
        "dev",
        "heldout_test",
    ):
        raise ValueError("Unrecognized run")
    path = split_folder(args.root, args.split)
    if args.split == "heldout_test":
        if (
            len(args.exclude_protocol) != 2
            or len({p.resolve() for p in args.exclude_protocol}) != 2
        ):
            raise ValueError("Two distinct exclusion protocols required")
        if not preflight(args, lock)["saved_results_verified"]:
            raise ValueError("Verify saved v3.6 dev before opening the reserved split")
    log = args.events or (
        d4.DEV_LOG if args.split == "dev" else frozen.baseline.v2.ARCHIVE_LOG
    )
    items, design = dataset.cohort(log, args.split, args.exclude_protocol)
    if design["split"] != args.split:
        raise ValueError("Split mismatch")
    inputs = path / "inputs"
    if args.command == "prepare":
        frozen.prepare_inputs(inputs, items, design, lock)
    else:
        frozen.validate_inputs(inputs, items, design, lock)
        outputs = evaluate(items, design, experiment.rankings(args.encoder))
        if args.command == "run":
            write(path / "results", outputs, lock)
        verify(path / "results", outputs, lock)
    return {
        "status": "PASS",
        "version": VERSION,
        "command": args.command,
        "source": lock,
        "applications": len(items),
        "split": args.split,
        "output": str(path),
    }
