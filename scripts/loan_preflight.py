"""Read-only release guard. Neither inference nor scoring is run on the test split."""

from __future__ import annotations

from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path

from scripts import loan_benchmark as cli
from src.evaluation import loan_compliance as loan
from src.kg import loan_encoder, loan_observations


def register(cmds):
    parser = cmds.add_parser(
        "preflight",
        help="Verify the v2 research inputs without running the official evaluation",
    )
    parser.add_argument("--bundle", type=Path, default=cli.DEFAULT_BUNDLE)
    parser.add_argument("--events", type=Path, default=cli.ARCHIVE_LOG)
    parser.add_argument(
        "--encoder", type=Path, default=cli.ROOT / "results/loan/encoder"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Require raw log, encoder and published dev replay",
    )
    parser.add_argument(
        "--require-legal",
        action="store_true",
        help="Also require independently assessed component inputs",
    )
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument(
        "--lock-sha256", help="Optional external trust anchor for the canonical lock"
    )


def check_dependencies(neural):
    paths = [cli.ROOT / "requirements-loan.txt"]
    if neural:
        paths.append(cli.ROOT / "requirements-loan-neural.txt")
    for path in paths:
        for line in path.read_text(encoding="utf8").splitlines():
            if "==" in line and not line.startswith("#"):
                name, expected = line.split("==")
                if version(name) != expected.strip():
                    raise ValueError(f"Unexpected version for {name}")


def data_checks(folder, lock):
    cli.verify_bundle(folder, lock)
    graph = cli.read(folder / "workflow_kg.json")
    if graph != cli.wf.compile_catalog():
        raise ValueError("Operational graph differs from the catalog")
    design = cli.read(cli.PROTOCOL)
    # Recreate masked inputs from pinned source bytes. Do not infer any test labels.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        if cli.prepare(Path(tmp)) != lock["bundle_sha256"]:
            raise ValueError("Input regeneration failed")
    seen = set()
    groups = set()
    sizes = {}
    for split in cli.bench.SPLITS:
        for prefix, role in (("", "workflow_gold"), ("d2_", "d2_gold")):
            rows = cli.lines(folder / f"{split}.{prefix}blind.jsonl")
            refs = cli.lines(folder / f"{split}.{role}.jsonl")
            names = {"predicate", "events", "uid"} | (
                {"complete_history"} if prefix else set()
            )
            uids = {r["uid"] for r in rows}
            if (
                any(set(r) != names for r in rows)
                or len(rows) != len(uids)
                or len(refs) != len(rows)
                or {r["uid"] for r in refs} != uids
                or seen & uids
            ):
                raise ValueError(
                    "Incorrect split, duplicate uid, or metadata in blind inputs"
                )
            seen.update(uids)
            if prefix:
                labels = defaultdict(set)
                counts = Counter()
                incomplete = set()
                for g in refs:
                    labels[g["rule_id"]].add(g["workflow_label"])
                    counts[g["family"]] += 1
                    if not g["complete_history"]:
                        incomplete.add(g["workflow_label"])
                if (
                    len(labels) != 22
                    or incomplete != set(cli.wf.LABELS)
                    or set(counts.values()) != {5}
                    or groups.intersection(counts)
                    or any(c != set(cli.wf.LABELS) for c in labels.values())
                    or len(counts)
                    != 22 * design["counterfactual"]["families_per_rule_per_split"]
                ):
                    raise ValueError("Counterfactual classes or grouping incorrect")
                groups.update(counts)
            sizes[split + ("_d2" if prefix else "_d1")] = len(rows)
    return sizes


def dev_check(folder):
    if not (folder / "dev").is_dir():
        raise ValueError("Run benchmark run --split dev first")
    cli.verify_run(folder, "dev")
    graph = cli.read(folder / "workflow_kg.json")
    for engine, prefix in [(cli.bench, ""), (cli.cf, "d2_")]:
        rows = cli.lines(folder / f"dev.{prefix}blind.jsonl")
        replay = list(engine.predict(rows, graph))
        if replay != cli.lines(folder / "dev" / f"{prefix}predictions.jsonl"):
            raise ValueError("Dev inference is not reproducible")
    return "reproduced"


def legal_check(args):
    import argparse
    import tempfile

    from scripts.run_loan_compliance import score

    if (
        not args.labels
        or not args.candidate
        or not (args.labels.parent / "protocol.json").is_file()
    ):
        raise ValueError(
            "Independent annotation packet and verified candidate required for legal evaluation"
        )
    with tempfile.TemporaryDirectory() as tmp:
        result = Path(tmp) / "audit.json"
        score(
            argparse.Namespace(labels=args.labels, candidate=args.candidate, out=result)
        )
        data = cli.read(result)
        if not data["decidable_reference"] or not data["eligible_component_units"]:
            raise ValueError("No eligible component with a decidable reference")
    return "verified packet, external adjudication still requires human confirmation"


def run(args):
    errors = {}
    result = {
        "legal_accuracy": "not assessed",
        "scope": "workflow, matched controls, retrieval",
        "provenance": cli.lock_digest() if cli.LOCK.is_file() else None,
    }

    def check(name, fn):
        try:
            result[name] = fn() or "verified"
        except (
            OSError,
            KeyError,
            ValueError,
            TypeError,
            RuntimeError,
            ImportError,
            IndexError,
            AttributeError,
        ) as exc:
            errors[name] = str(exc)

    def verify_sources():
        lock = cli.check_lock()
        if args.lock_sha256 and cli.lock_digest() != args.lock_sha256:
            raise ValueError("Unexpected external lock fingerprint")
        return data_checks(args.bundle, lock)

    def verify_raw():
        if cli.digest(args.events) != cli.read(cli.PROTOCOL)["screen_parquet_sha256"]:
            raise ValueError("Unexpected BPIC2017 parquet")

    def verify_neural():
        loan_encoder.validate(args.encoder)
        from src.kg.loan_encoder import rank

        names = cli.read(cli.wf.POLICY)["activities"]
        ranked = rank(args.encoder, {"create": "Create offer"}, sorted(names))
        if not ranked["create"]:
            raise ValueError("No neural candidates")

    def verify_domains():
        loan_observations.controls(
            cli.read(cli.ROOT / "configs/loan_observations.json")
        )
        mappings = loan.load_mapping(cli.read(cli.ROOT / "configs/loan_evidence.json"))
        kg = cli.read(cli.wf.POLICY)
        rules = loan.rule_catalog(kg["policy"], kg["rule_catalog"])
        return {
            "configured_components": len(rules),
            "eligible_by_default": sum(
                loan.measurement_policy(r, mappings)["eligible"] for r in rules.values()
            ),
        }

    check("datasets", verify_sources)
    check("runtime", lambda: check_dependencies(args.strict))
    check("legal_defaults", verify_domains)
    if args.strict:
        check("parquet", verify_raw)
        check("encoder", verify_neural)
        if "datasets" not in errors:
            check("dev", lambda: dev_check(args.bundle))
    if args.require_legal:
        check("legal_accuracy", lambda: legal_check(args))
    result.update(status="FAIL" if errors else "PASS", errors=errors)
    print(cli.bench.encode(result))
    return int(bool(errors))
