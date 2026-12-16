"""Control D4 inputs, offline replay and the frozen research release."""

import hashlib
import tempfile
from pathlib import Path

import pandas as pd

from scripts import loan_benchmark as v2
from scripts.loan_preflight import check_dependencies
from src.kg import loan_encoder
from src.loan_v3 import d4, experiment, metrics
from src.loan_v3.common import (
    CONFIG,
    ROOT,
    check_sha,
    digest,
    dump,
    encode,
    fresh,
    key,
    lines,
    read,
    seal,
    verify,
    write_rows,
)

DESIGN = ROOT / "configs/loan_v3_design.json"
LOCK = ROOT / "configs/loan_v3_lock.json"
FILES = ("predictions.jsonl", "metrics.json", "shortcut_audit.json", "rankings.json")


def lf_digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sources():
    files = [
        ROOT / "scripts/run_loan_v3.py",
        DESIGN,
        d4.ROOT / "configs/loan_v3_protocol.json",
        *sorted((ROOT / "src/loan_v3").glob("*.py")),
        *sorted((ROOT / "tests").glob("test_loan_v3*.py")),
    ]
    return {
        "version": CONFIG["version"],
        "v2": v2.lock_digest(),
        "sources_lf": {f.relative_to(ROOT).as_posix(): lf_digest(f) for f in files},
    }


def check_release(pin=None):
    v2.check_lock()
    if v2.lock_digest() != CONFIG["v2_sha256"] or read(LOCK) != sources():
        raise ValueError("Frozen source fingerprint differs")
    actual = lf_digest(LOCK)
    if pin is not None and actual != pin:
        raise ValueError("External v3 digest differs")
    if read(DESIGN)["protocol"] != key(CONFIG):
        raise ValueError("D4 protocol drift")
    return actual


def get_dev(source, dest):
    """Restore the identical 125 real dev applications on a machine without the QA folder."""
    check_sha(source, CONFIG["official_sha256"])
    name = "dev.workflow_gold.jsonl"
    path = check_sha(v2.DEFAULT_BUNDLE / name, v2.check_lock()["bundle_sha256"][name])
    cases = sorted(r["case_id"] for r in lines(path) if r["origin"] == "real")
    if len(cases) != len(set(cases)) or len(cases) != 125:
        raise ValueError("Unexpected dev cohort")
    df = pd.read_parquet(source, filters=[(d4.CASE, "in", cases)])
    if set(df[d4.CASE]) != set(cases):
        raise ValueError("Missing dev applications")
    df.to_parquet(dest, index=False)
    return check_sha(dest, CONFIG["dev_sha256"])


def inputs(root, split):
    folder = root / split / "inputs"
    if split == "dev" and read(folder / "manifest.json") != read(DESIGN):
        raise ValueError("D4 dev differs from the design")
    return d4.load(folder, split)


def check_panel(result, audit):
    if set(result["methods"]) != set(experiment.METHODS + experiment.CONTROLS):
        raise ValueError("Incomplete methods")
    for name in ("B5", "B6"):
        m = result["methods"][name]
        controls = m["by_group"]
        if (
            not controls["on_target"]["n"]
            or controls["off_target"]["n"] != controls["on_target"]["n"]
            or not m["all"]["decisions"]
            or m["all"]["request_units"] == 0
        ):
            raise ValueError(
                f"{name}: incomplete panel or degenerate abstention on dev"
            )
        if m["all"]["unsafe_confirmations"] or m["all"]["unsupported_decisions"]:
            raise ValueError(f"{name}: unsupported decision or link on dev")
        inv = m["invariance"]
        if not inv["n"] or inv["status"] != 1 or inv["requests"] != 1:
            raise ValueError(f"{name}: paired evidence changed on dev")
    if any(
        audit["audit"][s]
        for s in ("cross_group_duplicate_rows", "contradictory_blind_keys")
    ):
        raise ValueError("Repeated or inconsistent D4 data")
    if any(row.get("status_accuracy") == 1 for row in audit["features"].values()):
        raise ValueError("Perfect blind shortcut on dev")


def replay(root, split, encoder):
    folder = root / split
    # Load only masked rows for prediction. The scorer reads the reference after publication to staging.
    meta = verify(folder / "inputs", "d4", d4.FILES)
    if meta.get("split") != split or (split == "dev" and meta != read(DESIGN)):
        raise ValueError("Wrong input cohort")
    ranks = experiment.rankings(encoder)
    with fresh(folder / "results") as dest:
        dump(dest / "rankings.json", ranks)
        write_rows(
            dest / "predictions.jsonl",
            experiment.predict(lines(folder / "inputs/blind.jsonl"), ranks),
        )
        blind, gold, _ = inputs(root, split)
        report = metrics.score(
            gold, lines(dest / "predictions.jsonl"), bootstrap=CONFIG["bootstrap"]
        )
        audit = metrics.shortcuts(blind, gold)
        if split == "dev":
            check_panel(report, audit)
        dump(dest / "metrics.json", report)
        dump(dest / "shortcut_audit.json", audit)
        seal(
            dest,
            "results",
            source=key(sources()),
            split=split,
            inputs=key(meta),
            encoder=loan_encoder.REVISION,
            legal_verdict=False,
        )
    return compact(report)


def compact(report):
    return {
        name: {
            k: stats["all"][k]
            for k in (
                "n",
                "status_accuracy",
                "unsafe_confirmations",
                "unsupported_decisions",
                "minimal_exact_when_needed",
                "hidden_top1",
            )
        }
        for name, stats in report["methods"].items()
    }


def verify_run(root, split, encoder):
    folder = root / split / "results"
    meta = verify(folder, "results", FILES)
    if (
        meta.get("split") != split
        or meta.get("source") != key(sources())
        or meta.get("encoder") != loan_encoder.REVISION
        or meta.get("legal_verdict") is not False
        or meta.get("inputs") != key(read(root / split / "inputs/manifest.json"))
    ):
        raise ValueError("Run does not match source or inputs")
    blind, gold, design = inputs(root, split)
    ranks = experiment.rankings(encoder)
    predictions = lines(folder / "predictions.jsonl")
    if (
        read(folder / "rankings.json") != ranks
        or list(experiment.predict(blind, ranks)) != predictions
    ):
        raise ValueError("Cannot reproduce sealed predictions")
    result = metrics.score(gold, predictions, bootstrap=CONFIG["bootstrap"])
    audit = metrics.shortcuts(blind, gold)
    if encode(result) != encode(read(folder / "metrics.json")) or encode(
        audit
    ) != encode(read(folder / "shortcut_audit.json")):
        raise ValueError("Recomputed metrics disagree")
    if split == "dev":
        check_panel(result, audit)
    return design


def preflight(root, encoder, pin=None):
    fingerprint = check_release(pin)
    check_dependencies(True)
    design = verify_run(root, "dev", encoder)
    return {
        "status": "PASS",
        "release": fingerprint,
        "dev_reproduced": True,
        "applications": design["applications"],
        "items": design["items"],
        "legal_accuracy": "not assessed",
        "reviewer_effect": "not assessed",
    }


def prepare(root, split, source, packets):
    # Bind the output to a new run. Never write into the v2 bundle.
    if root.resolve().is_relative_to(v2.DEFAULT_BUNDLE.resolve()):
        raise ValueError("Keep outputs outside v2")
    with fresh(root / split) as dest:
        if split == "dev" and digest(source) == CONFIG["official_sha256"]:
            source = get_dev(source, dest / "dev.parquet")
        design = d4.prepare(
            dest / "inputs", split, source, packets, root / "dev/inputs"
        )
        if split == "dev" and read(dest / "inputs/manifest.json") != read(DESIGN):
            raise ValueError("Recreated data differs from frozen dev")
    return design


def confirm_reserved(root, source, packets):
    """Rebuild from pinned raw bytes and exclusion lists before the single reserved attempt."""
    with tempfile.TemporaryDirectory() as tmp:
        check = Path(tmp) / "reference"
        d4.prepare(check, "heldout_test", source, packets, root / "dev/inputs")
        if read(check / "manifest.json") != read(
            root / "heldout_test/inputs/manifest.json"
        ):
            raise ValueError("Reserved inputs or exclusions were changed")
        inputs(root, "heldout_test")
