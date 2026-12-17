"""Versioned offline release, paired benchmark and strict replay."""

from argparse import Namespace
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from qa.package_loan_v36 import pack
from src.loan_v3 import common, d4, experiment
from src.loan_v32.storage import fresh
from src.loan_v35 import dataset
from src.loan_v36 import release as baseline

from . import HOME, PROTOCOL, VERSION, controls, policy

ROOT = common.ROOT
BASE = ROOT / "results/loan/workflow_v37"
LOCK = HOME / "lock.json"
ARCHIVE = ROOT / "archive/bpic2017-workflow-v3.7.zip"
lf = baseline.frozen.baseline.lf_digest
FILES = ("metrics.json", "predictions.jsonl", "rankings.json", "return_controls.jsonl")


def inputs():
    baseline.check(PROTOCOL["baseline_v36"])
    paths = {
        p for suffix in ("*.py", "*.json") for p in HOME.rglob(suffix) if p != LOCK
    }
    paths.add(baseline.LOCK)
    if any(p.is_symlink() or not p.resolve().is_relative_to(ROOT) for p in paths):
        raise ValueError("Unexpected release source path")
    sources = common.read(baseline.LOCK)["sources_lf"] | {
        p.relative_to(ROOT).as_posix(): lf(p) for p in paths
    }
    return {
        "version": VERSION,
        "baseline": PROTOCOL["baseline_v36"],
        "sources_lf": sources,
    }


def check(pin):
    if not pin or not LOCK.is_file() or LOCK.is_symlink() or lf(LOCK) != pin:
        raise ValueError("Supply the trusted v3.7 lock SHA-256")
    if common.read(LOCK) != inputs() or common.read(HOME / "protocol.json") != PROTOCOL:
        raise ValueError("Release files changed")
    policy.catalog()
    return pin


def freeze():
    policy.catalog()
    common.dump(LOCK, inputs())
    return check(lf(LOCK))


def archive(pin, output=ARCHIVE):
    check(pin)
    sources = common.read(LOCK)["sources_lf"] | {"v37/lock.json": pin}
    files = {}
    for name in sorted(set(sources) | set(common.read(HOME / "documents.json"))):
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError("Unexpected archive path")
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if name in sources and sha256(data).hexdigest() != sources[name]:
            raise ValueError("Changed source while packaging")
        files[name] = data
    data = pack(files)
    digest = sha256(data).hexdigest()
    with ZipFile(BytesIO(data)) as z:
        if z.testzip() or set(z.namelist()) != set(files):
            raise ValueError("Invalid archive")
    output.parent.mkdir(parents=True, exist_ok=True)
    for target, body in [
        (output, data),
        (output.with_suffix(".zip.sha256"), f"{digest}  {output.name}\n".encode()),
    ]:
        if target.exists():
            if target.read_bytes() != body:
                raise ValueError(f"Refusing to overwrite {target.name}")
        else:
            with target.open("xb") as f:
                f.write(body)
    return {"sha256": digest, "files": len(files)}


def separate(root):
    baseline.separate(root)
    if root.resolve().is_relative_to(
        baseline.BASE.resolve()
    ) or root.resolve().is_relative_to(HOME):
        raise ValueError("Keep outputs outside frozen runs and sources")


def evaluate(items, design, ranks):
    rows, reference = baseline.frozen.evaluate(items, ranks, design)
    corrected, study, counts = controls.panel(
        items, rows, ranks, reference["neural_study"]
    )
    # Preserve the historical report by fingerprint. Never expose an unqualified control in the new study.
    metrics = {
        "version": VERSION,
        "design": design,
        "unit": "application",
        "reference_v35": common.key(reference),
        "neural_study": study,
        "return_controls": counts,
        "legal_accuracy": "not assessed",
        "human_effect": "not assessed",
    }
    for key in (
        "information_limits",
        "natural",
        "synthetic",
        "paired_top1",
        "policy_contrasts",
        "ranking",
        "simulated_opening",
        "budgets",
    ):
        if key in reference:
            metrics.setdefault("historical_v35", {})[key] = reference[key]
    if design["split"] == "dev":
        from .diagnostics import diagnostics

        metrics["dev_only"] = diagnostics()
    return {
        "metrics.json": metrics,
        "predictions.jsonl": rows,
        "rankings.json": ranks,
        "return_controls.jsonl": corrected,
    }


def output(folder, artifacts, pin, write=False):
    meta = {"source": pin, "version": VERSION, "study_protocol": common.key(PROTOCOL)}
    if write:
        with fresh(folder) as dest:
            for name, body in artifacts.items():
                (common.write_rows if name.endswith(".jsonl") else common.dump)(
                    dest / name, body
                )
            common.seal(dest, "d4-v37", **meta)
    manifest = common.verify(folder, "d4-v37", FILES)
    if any(manifest.get(k) != v for k, v in meta.items()):
        raise ValueError("Wrong release or protocol")
    for name, body in artifacts.items():
        actual = (common.lines if name.endswith(".jsonl") else common.read)(
            folder / name
        )
        if common.encode(actual) != common.encode(body):
            raise ValueError(f"Replay differs for {name}")


def preflight(args, pin):
    old = baseline.preflight(
        Namespace(root=baseline.BASE, encoder=args.encoder), PROTOCOL["baseline_v36"]
    )
    if not old["saved_results_verified"]:
        raise ValueError("Reproduce v3.6 development run first")
    path = baseline.split_folder(args.root, "dev")
    items, design = dataset.cohort(d4.DEV_LOG, "dev", [])
    baseline.frozen.validate_inputs(path / "inputs", items, design, pin)
    artifacts = evaluate(items, design, experiment.rankings(args.encoder))
    metrics = artifacts["metrics.json"]
    if metrics["reference_v35"] != common.key(
        common.read(baseline.frozen.BASE / "dev/results/metrics.json")
    ):
        raise ValueError("Historical replay differs")
    output(path / "results", artifacts, pin)
    from .workflow import verify_workflow

    folder = path / "workflow"
    encoder = args.encoder if common.read(folder / "screen/affinity.json") else None
    review = verify_workflow(folder, d4.DEV_LOG, pin, encoder)
    if (review["applications"], review["events"], review["r12"]["active"]) != (
        125,
        4800,
        91,
    ):
        raise ValueError("Development screen drifted")
    return {
        "status": "PASS",
        "version": VERSION,
        "source": pin,
        "saved_results_verified": True,
        "applications": len(items),
        "review": review,
        "return_controls": metrics["return_controls"],
        "dev_only": metrics["dev_only"],
    }


def execute(args):
    pin = check(args.lock_sha256)
    separate(args.root)
    if args.command == "preflight":
        return preflight(args, pin)
    if args.command not in ("prepare", "run", "verify") or args.split not in (
        "dev",
        "heldout_test",
    ):
        raise ValueError("Unrecognized run")
    path = baseline.split_folder(args.root, args.split)
    if args.split == "heldout_test":
        if (
            len(args.exclude_protocol) != 2
            or len({p.resolve() for p in args.exclude_protocol}) != 2
        ):
            raise ValueError("Two distinct exclusion protocols required")
        d4.review_exclusions(args.exclude_protocol)
        if not preflight(args, pin)["saved_results_verified"]:
            raise ValueError("Verify saved dev results first")
    log = args.events or (
        d4.DEV_LOG if args.split == "dev" else baseline.frozen.baseline.v2.ARCHIVE_LOG
    )
    items, design = dataset.cohort(log, args.split, args.exclude_protocol)
    if design["split"] != args.split:
        raise ValueError("Split mismatch")
    if args.command == "prepare":
        baseline.frozen.prepare_inputs(path / "inputs", items, design, pin)
    else:
        baseline.frozen.validate_inputs(path / "inputs", items, design, pin)
        output(
            path / "results",
            evaluate(items, design, experiment.rankings(args.encoder)),
            pin,
            args.command == "run",
        )
    return {
        "status": "PASS",
        "command": args.command,
        "source": pin,
        "version": VERSION,
        "split": args.split,
        "applications": len(items),
        "output": str(path),
    }
