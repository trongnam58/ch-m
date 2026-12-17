"""Source and input binding for local D4.5 runs. Never read a reserved cohort on preflight."""

from src.loan_v3 import common, d4, experiment
from src.loan_v3 import release as baseline
from src.loan_v31 import release as earlier
from src.loan_v32 import release as intermediate
from src.loan_v32.storage import fresh
from src.loan_v33 import release as legacy
from src.loan_v34 import dataset as prior_data
from src.loan_v34 import release as previous

from . import PROTOCOL, VERSION, benchmark, dataset, limits

ROOT = common.ROOT
BASE = ROOT / "results/loan/workflow_v35"
LOCK = ROOT / "configs/loan_v35_lock.json"
PIN = PROTOCOL["baseline_v34"]
OUTPUTS = ("metrics.json", "predictions.jsonl", "rankings.json")


def sources():
    files = [
        ROOT / "scripts/run_loan_v35.py",
        ROOT / "configs/loan_v35_protocol.json",
        ROOT / "qa/dev_loan_v35.py",
        ROOT / "qa/package_loan_v35.py",
        ROOT / "requirements-v33.txt",
        *sorted((ROOT / "src/loan_v35").glob("*.py")),
        *sorted((ROOT / "tests").glob("test_v35*.py")),
    ]
    return {
        "version": VERSION,
        "v34": PIN,
        "sources_lf": {
            p.relative_to(ROOT).as_posix(): baseline.lf_digest(p) for p in files
        },
    }


def check(pin=None):
    previous.check(PIN)
    if common.read(LOCK) != sources():
        raise ValueError("3.5 source differs from lock")
    actual = baseline.lf_digest(LOCK)
    if pin and pin != actual:
        raise ValueError("3.5 external lock mismatch")
    return actual


def prepare_inputs(folder, items, design, lock):
    with fresh(folder) as dest:
        common.dump(dest / "design.json", design)
        inbox = dest / "queries"
        inbox.mkdir()
        for r in items:
            events = dataset.blind(r["events"])
            uid = common.key("query", events)
            common.dump(inbox / (uid + ".json"), {"uid": uid, "events": events})
        common.seal(
            dest,
            "private-inputs",
            version=VERSION,
            source=lock,
            design=common.key(design),
        )


def validate_inputs(folder, items, design, lock):
    meta = common.read(folder / "manifest.json")
    if (
        meta
        != {
            "kind": "private-inputs",
            "protocol": common.key(common.CONFIG),
            "files": {"design.json": common.digest(folder / "design.json")},
            "version": VERSION,
            "source": lock,
            "design": common.key(design),
        }
        or common.read(folder / "design.json") != design
        or {p.name for p in folder.iterdir()}
        != {"queries", "manifest.json", "design.json"}
    ):
        raise ValueError("Input manifest changed")
    inbox = folder / "queries"
    if inbox.is_symlink() or len(list(inbox.iterdir())) != len(items):
        raise ValueError("Unexpected queries")
    for r in items:
        events = dataset.blind(r["events"])
        uid = common.key("query", events)
        file = inbox / (uid + ".json")
        if file.is_symlink() or common.read(file) != {"uid": uid, "events": events}:
            raise ValueError("Masked query changed")


def evaluate(items, ranks, design):
    predictions = list(benchmark.predictions(items, ranks))
    metrics = benchmark.score(items, predictions, ranks=ranks)
    report = {
        "version": VERSION,
        "unit": "application",
        "design": design,
        "legal_accuracy": "not assessed",
        "human_effect": "not assessed",
        **metrics,
        "neural_study": benchmark.neural_study(items, predictions, ranks),
    }
    if design["split"] == "dev":
        report["synthetic"] = benchmark.synthetic(ranks)
        report["information_limits"] = limits.report()
    return predictions, report


def execute(args):
    lock = check(args.lock_sha256)
    if args.command == "preflight":
        baseline.preflight(common.BASE, args.encoder, earlier.PIN)
    if args.split == "heldout_test" and (
        not args.lock_sha256 or len(args.exclude_protocol) != 2
    ):
        raise ValueError(
            "Reserved split requires external lock and both pinned exclusion protocols"
        )
    if args.split == "heldout_test":
        from argparse import Namespace

        dev = Namespace(
            **(
                vars(args)
                | {
                    "split": "dev",
                    "command": "preflight",
                    "events": None,
                    "exclude_protocol": [],
                }
            )
        )
        if not execute(dev)["saved_results_verified"]:
            raise ValueError("Prepare and verify 3.5 dev first")
    if any(
        args.root.resolve().is_relative_to(base.resolve())
        for base in (
            common.BASE,
            earlier.BASE,
            intermediate.BASE,
            legacy.BASE,
            previous.BASE,
        )
    ):
        raise ValueError("Keep 3.5 outputs separate from previous baselines")
    source = args.events or (
        d4.DEV_LOG if args.split == "dev" else baseline.v2.ARCHIVE_LOG
    )
    items, design = dataset.cohort(source, args.split, args.exclude_protocol)
    path = args.root / args.split
    if args.command == "prepare":
        prepare_inputs(path / "inputs", items, design, lock)
        return design
    if (
        args.command != "preflight"
        or (path / "inputs").exists()
        or (path / "results").exists()
    ):
        validate_inputs(path / "inputs", items, design, lock)
    ranks = experiment.rankings(args.encoder)
    out = path / "results"
    if args.command == "preflight":
        rows, report = evaluate(items, ranks, design)
        if (
            design["applications"] != 64
            or design["private_reference_sha256"]
            != common.read(ROOT / "configs/loan_v35_protocol.json")["dev_reference"]
        ):
            raise ValueError("Dev cohort drift")
        prior, _ = prior_data.cohort(d4.DEV_LOG, "dev", [])
        if any(
            (x["group"], x["status"], x["owner"], dataset.blind(x["events"]))
            != (y["group"], y["status"], y["owner"], prior_data.blind(y["events"]))
            for x, y in zip(items, prior, strict=True)
        ):
            raise ValueError("Dev comparison is no longer paired with v3.4")
        neural = report["neural_study"]
        if {p["n"] for p in neural["paired_panels"].values()} != {14} or neural[
            "excluded_non_competing"
        ] != 50:
            raise ValueError("Dev ranking cohort drift")
        panel = report["synthetic"]
        if panel["methods"]["last_return"]["both_correct"] or any(
            panel["methods"][m]["unsafe"]
            or panel["methods"][m]["exact_witnesses"] != 80
            or panel["requests"][m + "_exact"] != 32
            for m in ("B5", "B6")
        ):
            raise ValueError("Counterfactual checks failed")
        for subset, expected in (
            (panel, 40),
            (panel["interleaved"], 40),
            (panel["event_id_pairs"], 16),
        ):
            if subset["pairs"] != expected or any(
                subset["methods"][method]["both_exact"] != expected
                for method in ("B5", "B6", "sql_guard")
            ):
                raise ValueError("Synthetic evidence or SQL disagreement")
        if panel["event_id_pairs"]["methods"]["position"]["both_exact"] != 0:
            raise ValueError("Synthetic position-only control failed")
        if out.exists():
            verify(out, rows, report, ranks, lock)
        return {
            "status": "PASS",
            "source": lock,
            "applications": len(items),
            "paired_with_v34": True,
            "competing_applications": neural["paired_panels"]["natural"]["n"],
            "synthetic_pairs": {"original": 40, "interleaved": 40, "event_id": 16},
            "finite_worlds": 256,
            "saved_results_verified": out.exists(),
            "legal_accuracy": "not assessed",
            "human_effect": "not assessed",
        }
    if args.command == "run":
        with fresh(out) as dest:
            rows, report = evaluate(items, ranks, design)
            common.write_rows(dest / "predictions.jsonl", rows)
            common.dump(dest / "metrics.json", report)
            common.dump(dest / "rankings.json", ranks)
            common.seal(
                dest,
                "private-results",
                source=lock,
                version=VERSION,
                design=common.key(design),
            )
    elif args.command == "verify":
        rows, report = evaluate(items, ranks, design)
        verify(out, rows, report, ranks, lock)
    return {
        "status": "PASS",
        "command": args.command,
        "applications": len(items),
        "metrics": str(out / "metrics.json"),
    }


def verify(out, rows, report, ranks, lock):
    meta = common.verify(out, "private-results", OUTPUTS)
    if (
        meta.get("source") != lock
        or meta.get("version") != VERSION
        or meta.get("design") != common.key(report["design"])
        or common.encode(common.lines(out / "predictions.jsonl")) != common.encode(rows)
        or common.encode(common.read(out / "rankings.json")) != common.encode(ranks)
        or common.encode(common.read(out / "metrics.json")) != common.encode(report)
    ):
        raise ValueError("Failed to reproduce evidence run")
