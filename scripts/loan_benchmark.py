"""CLI for offline, locked application-level replay and raw-log screening."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import tempfile
from collections import Counter
from contextlib import contextmanager
from importlib.metadata import version
from itertools import groupby
from pathlib import Path

from scripts.fetch_loan_benchmark import COMMIT, FILES, ROOT, inputs
from src.evaluation import loan_benchmark as bench
from src.evaluation import loan_counterfactual as cf
from src.kg import loan_workflow as wf

PROTOCOL = ROOT / "configs/loan_benchmark_protocol_v2.json"
LOCK = ROOT / "configs/loan_benchmark_lock_v2.json"
DEFAULT_BUNDLE = ROOT / "results/loan/workflow_v2"
EXPECTED = {"workflow_kg.json", "published.json"} | {
    f"{split}.{kind}.jsonl"
    for split in bench.SPLITS
    for kind in ("blind", "workflow_gold", "d2_blind", "d2_gold")
}
ARCHIVE_LOG = Path.home() / "nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
SOURCES = (
    PROTOCOL,
    wf.CATALOG,
    wf.POLICY,
    Path(__file__),
    Path(bench.__file__),
    Path(wf.__file__),
    ROOT / "scripts/fetch_loan_benchmark.py",
    ROOT / "scripts/run_pipeline.py",
    ROOT / "scripts/run_loan_compliance.py",
    ROOT / "requirements-loan.txt",
    ROOT / "requirements-loan-neural.txt",
    ROOT / "scripts/study_loan_offer_review.py",
    ROOT / "scripts/loan_preflight.py",
    ROOT / "src/loan_vendor/graphcompliance_common.py",
    ROOT / "src/kg/legal_graph_builder.py",
    ROOT / "src/kg/schema.py",
    ROOT / "src/kg/__init__.py",
    ROOT / "scripts/verify_loan_credit_audit.py",
    ROOT / "qa/test_loan_preflight.py",
    ROOT / "tests/test_loan_v2.py",
    *sorted((ROOT / "src/evaluation").glob("loan_*.py")),
    *sorted((ROOT / "src/kg").glob("loan_*.py")),
    *(
        ROOT / "configs" / f"loan_{name}.json"
        for name in ("components", "domain", "evidence", "observations", "rule_catalog")
    ),
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lines(path):
    with path.open(encoding="utf-8-sig") as stream:
        return [json.loads(line) for line in stream]


def dump(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(
            value, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2
        )
        stream.write("\n")


def write_rows(path, rows):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        for row in rows:
            stream.write(bench.encode(row) + "\n")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def lock_digest():
    return hashlib.sha256(LOCK.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def fingerprints(folder, names):
    return {name: digest(folder / name) for name in names}


def stamp():
    return {
        "version": read(PROTOCOL)["version"],
        "public_commit": COMMIT,
        "public_sha256": FILES,
        "sources_sha256_lf": {
            p.resolve().relative_to(ROOT).as_posix(): hashlib.sha256(
                p.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
            for p in SOURCES
        },
        "runtime": {
            "python": platform.python_version(),
            "pandas": version("pandas"),
            "pyarrow": version("pyarrow"),
        },
    }


@contextmanager
def fresh(target):
    """Publish a complete new directory, never replace an existing experiment."""
    if target.exists():
        raise FileExistsError(f"Use a new output directory: {target}")
    target.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".workflow-") as tmp:
        yield Path(tmp)
        Path(tmp).rename(target)


def prepare(folder):
    files = inputs()
    graph = wf.compile_catalog()
    blind, gold = bench.partition(
        read(files["benchmark_rules_30"]),
        read(files["benchmark_items"]),
        graph,
        read(PROTOCOL),
    )
    dump(folder / "workflow_kg.json", graph)
    dump(folder / "published.json", read(files["real_vs_injected_audit"])["models"])
    for split in bench.SPLITS:
        write_rows(folder / f"{split}.blind.jsonl", blind[split])
        write_rows(folder / f"{split}.workflow_gold.jsonl", gold[split])
    for split, features, targets in cf.generate(
        graph, read(PROTOCOL)["counterfactual"]
    ):
        write_rows(folder / f"{split}.d2_blind.jsonl", features)
        write_rows(folder / f"{split}.d2_gold.jsonl", targets)
    return fingerprints(folder, sorted(p.name for p in folder.iterdir()))


def freeze(path):
    """For a new, explicitly versioned protocol only. Does not run the predictor."""
    if path.exists():
        raise FileExistsError(f"Existing lock is immutable: {path}")
    with tempfile.TemporaryDirectory() as tmp:
        bundle = prepare(Path(tmp))
    dump(path, {**stamp(), "bundle_sha256": bundle})


def check_lock():
    locked = read(LOCK)
    for field, value in stamp().items():
        if locked.get(field) != value:
            raise ValueError(
                f"Frozen benchmark differs in {field}. Use the pinned environment and sources."
            )
    check_inventory(locked.get("bundle_sha256"))
    return locked


def check_inventory(expected):
    if (
        not isinstance(expected, dict)
        or set(expected) != EXPECTED
        or not all(
            isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v)
            for v in expected.values()
        )
    ):
        raise ValueError("Prepared benchmark contents changed: invalid lock inventory")


def verify_bundle(folder, lock):
    expected = lock["bundle_sha256"]
    check_inventory(expected)
    if fingerprints(folder, expected) != expected:
        raise ValueError("Prepared benchmark contents changed")


def manifest(folder, names, **extra):
    dump(
        folder / "manifest.json",
        dict(
            lock_sha256=lock_digest(), files_sha256=fingerprints(folder, names), **extra
        ),
    )


def verify_run(folder, split):
    path = folder / split
    if not path.exists():
        return
    meta = read(path / "manifest.json")
    expected = {
        "predictions.jsonl",
        "metrics.json",
        "d2_predictions.jsonl",
        "d2_metrics.json",
    }
    if meta.get("external_sha256"):
        expected.add("external.jsonl")
        if digest(path / "external.jsonl") != meta["external_sha256"]:
            raise ValueError("External predictions changed")
    if (
        meta.get("split") != split
        or meta.get("lock_sha256") != lock_digest()
        or set(meta["files_sha256"]) != expected
        or fingerprints(path, expected) != meta["files_sha256"]
    ):
        raise ValueError("Benchmark run or lock changed")
    if (path / "external.jsonl").exists() != bool(meta.get("external_sha256")):
        raise ValueError("Unexpected external submission")
    # Recompute published numbers only for an existing run.
    peer = lines(path / "external.jsonl") if meta.get("external_sha256") else None
    report, matched = rescore(folder, path, split, peer)
    if bench.encode(report) != bench.encode(
        read(path / "metrics.json")
    ) or bench.encode(matched) != bench.encode(read(path / "d2_metrics.json")):
        raise ValueError("Reported metrics differ from predictions")


def rescore(folder, path, split, peer):
    if peer is not None and any(set(p) != {"uid", "label"} for p in peer):
        raise ValueError("Blind external comparison accepts uid,label only")
    report = bench.score(
        lines(folder / f"{split}.workflow_gold.jsonl"),
        lines(path / "predictions.jsonl"),
        peer,
    )
    report.update(split=split, design=read(PROTOCOL)["design"], primary=wf.CHANNELS[0])
    if split == "heldout_test":
        report["reported_only_not_paired"] = bench.published_comparison(
            report, {"models": read(folder / "published.json")}
        )
    matched = cf.score(
        lines(folder / f"{split}.d2_gold.jsonl"), lines(path / "d2_predictions.jsonl")
    )
    return report, matched


def replay(folder, split, external):
    with fresh(folder / split) as dest:
        names = [
            "predictions.jsonl",
            "metrics.json",
            "d2_predictions.jsonl",
            "d2_metrics.json",
        ]
        graph = read(folder / "workflow_kg.json")
        write_rows(
            dest / names[0],
            bench.predict(lines(folder / f"{split}.blind.jsonl"), graph),
        )
        write_rows(
            dest / "d2_predictions.jsonl",
            cf.predict(lines(folder / f"{split}.d2_blind.jsonl"), graph),
        )
        # The inference stage returns before any reference labels or peer outputs are loaded.
        peer = None
        if external is not None:
            peer = lines(external)
            write_rows(dest / "external.jsonl", peer)
            names.append("external.jsonl")
        report, matched = rescore(folder, dest, split, peer)
        dump(dest / "d2_metrics.json", matched)
        dump(dest / names[1], report)
        manifest(
            dest,
            names,
            split=split,
            external_sha256=digest(dest / "external.jsonl")
            if peer is not None
            else None,
        )
        print(bench.encode(report["all"]))


def screen_rows(frame, graph):
    """Stream the full control panel without multiplying the input DataFrame by 44."""
    controls = wf.plans(graph)
    allowed = {r.signature(): r for r in controls.values()}
    if (
        frame.empty
        or frame[wf.CASE].isna().any()
        or frame[wf.CASE].astype(str).str.strip().eq("").any()
    ):
        raise ValueError(
            "Expected nonempty event data with complete application identifiers"
        )
    for case_id, group in frame.groupby(wf.CASE, sort=False, observed=True):
        case = wf.Application(group.to_dict("records"))
        for key, rule in controls.items():
            pair = wf.paired(case, rule, allowed)
            for verdict in pair.values():
                verdict["open_world"] = wf.assess(rule, verdict)
            yield {
                "case_id": str(case_id),
                "event_count": len(group),
                "rule_id": key,
                **pair,
            }


def summarize_screen(path, graph):
    controls = wf.plans(graph)
    stats = {
        "applications": 0,
        "events": 0,
        "applications_with_label_change": 0,
        "active_applications": dict.fromkeys(wf.CHANNELS, 0),
        "open_world_decided_applications": dict.fromkeys(wf.CHANNELS, 0),
        "open_world_applications_with_alert": dict.fromkeys(wf.CHANNELS, 0),
        "active_excluding_existence": dict.fromkeys(wf.CHANNELS, 0),
        "applications_with_alert": dict.fromkeys(wf.CHANNELS, 0),
        "by_rule": {
            k: {
                "label_changes": 0,
                "activation_changes": 0,
                "open_world": {c: Counter() for c in wf.CHANNELS},
                **{c: Counter() for c in wf.CHANNELS},
            }
            for k in wf.plans(graph)
        },
    }
    seen = set()
    with path.open(encoding="utf8") as stream:
        for case_id, items in groupby(
            map(json.loads, stream), key=lambda r: r["case_id"]
        ):
            if not case_id.strip() or case_id in seen:
                raise ValueError("Invalid or duplicate application")
            seen.add(case_id)
            group = list(items)
            n = group[0]["event_count"]
            if type(n) is not int or n < 1:
                raise ValueError("Expected positive event count")
            used = set()
            decided_open, alerts_open = set(), set()
            stats["applications"] += 1
            stats["events"] += n
            active, relational, alerts = set(), set(), set()
            changed = False
            for record in group:
                key = record["rule_id"]
                if key not in controls or key in used or record["event_count"] != n:
                    raise ValueError(
                        "Unknown or duplicate rule or inconsistent event count"
                    )
                used.add(key)
                rule = controls[key]
                pair = {ch: record[ch] for ch in wf.CHANNELS}
                counts = stats["by_rule"][key]
                for channel, verdict in pair.items():
                    counts[channel][verdict["reason"]] += 1
                    bench.validate_prediction(verdict)
                    if verdict["open_world"] != wf.assess(rule, verdict) or any(
                        i >= n for i in verdict["witness_rows"]
                    ):
                        raise ValueError("Inconsistent status or witness")
                    counts["open_world"][channel][verdict["open_world"]] += 1
                    if verdict["open_world"] in ("ENTAILED", "CONTRADICTED"):
                        decided_open.add(channel)
                    if verdict["open_world"] == "CONTRADICTED":
                        alerts_open.add(channel)
                    if verdict["active"]:
                        active.add(channel)
                        if rule.template != "Existence":
                            relational.add(channel)
                    if verdict["label"] == "CONTRADICTED":
                        alerts.add(channel)
                first, second = (pair[ch] for ch in wf.CHANNELS)
                if first["label"] != second["label"]:
                    counts["label_changes"] += 1
                    changed = True
                if first["active"] != second["active"]:
                    counts["activation_changes"] += 1
            if used != controls.keys():
                raise ValueError("Incomplete screen")
            for channel in decided_open:
                stats["open_world_decided_applications"][channel] += 1
            for channel in alerts_open:
                stats["open_world_applications_with_alert"][channel] += 1
            for channel in active:
                stats["active_applications"][channel] += 1
            for channel in relational:
                stats["active_excluding_existence"][channel] += 1
            for channel in alerts:
                stats["applications_with_alert"][channel] += 1
            stats["applications_with_label_change"] += int(changed)

    if not seen:
        raise ValueError("Empty screen")
    for counts in stats["by_rule"].values():
        for channel in wf.CHANNELS:
            reasons = counts[channel]
            if sum(reasons.values()) != stats["applications"]:
                raise ValueError("Incomplete screen")
            active = reasons["SATISFIED"] + reasons["VIOLATION"]
            counts[channel] = {
                "reasons": reasons,
                "active": active,
                "active_coverage": active / stats["applications"],
                "decided": active + reasons["VACUOUS"],
            }
    return stats


def verify_screen_totals(folder):
    graph = wf.compile_catalog()
    if graph != read(folder / "workflow_kg.json") or bench.encode(
        summarize_screen(folder / "workflow.jsonl", graph)
    ) != bench.encode(read(folder / "coverage.json")):
        raise ValueError("Screen totals do not match workflow rows")


def screen(events, target, exploratory=False):
    import pandas as pd
    import pyarrow.parquet as pq

    sha = digest(events)
    if not exploratory and sha != read(PROTOCOL)["screen_parquet_sha256"]:
        raise ValueError(
            "Different input log. Use --exploratory for a non-protocol screen."
        )
    graph = wf.compile_catalog()
    fields = [wf.CASE, wf.ACT, wf.TIME]
    schema = pq.read_schema(events).names
    fields.extend(k for k in wf.attributes(graph) if k in schema)
    frame = pd.read_parquet(events, columns=fields)
    with fresh(target) as dest:
        write_rows(dest / "workflow.jsonl", screen_rows(frame, graph))
        stats = summarize_screen(dest / "workflow.jsonl", graph)
        dump(dest / "coverage.json", stats)
        dump(dest / "workflow_kg.json", graph)
        manifest(
            dest,
            ["workflow.jsonl", "coverage.json", "workflow_kg.json"],
            input_sha256=sha,
            exploratory=exploratory,
            legal_verdict=False,
        )
        print(f"{stats['applications']} applications, {stats['events']} events")


def verify_screen(folder):
    meta = read(folder / "manifest.json")
    names = ("workflow.jsonl", "coverage.json", "workflow_kg.json")
    if (
        meta.get("lock_sha256") != lock_digest()
        or type(meta.get("exploratory")) is not bool
        or not re.fullmatch("[a-f0-9]{64}", str(meta.get("input_sha256")))
        or meta.get("legal_verdict") is not False
        or meta.get("files_sha256") != fingerprints(folder, names)
        or (
            not meta.get("exploratory")
            and meta.get("input_sha256") != read(PROTOCOL)["screen_parquet_sha256"]
        )
    ):
        raise ValueError("Workflow screen or lock changed")
    verify_screen_totals(folder)


def register(cmds):
    parser = cmds.add_parser(
        "benchmark", help="BPIC2017 workflow controls and public fixed-rule replay"
    )
    operations = parser.add_subparsers(dest="operation", required=True)
    for operation, desc in (
        ("prepare", "Create a new locked bundle without predicting"),
        ("verify", "Check the frozen sources, bundle and any completed runs"),
        ("run", "Run both channels once on one split (default dev)"),
        ("screen", "Apply 22 controls to BPIC2017 parquet without benchmark labels"),
    ):
        sub = operations.add_parser(operation, help=desc)
        sub.add_argument("--out", type=Path, required=True)
        if operation == "run":
            sub.add_argument("--split", choices=bench.SPLITS, default="dev")
            sub.add_argument(
                "--external",
                type=Path,
                help="Optional peer prediction JSONL for this split",
            )
        elif operation == "screen":
            sub.add_argument("--events", type=Path, default=ARCHIVE_LOG)
            sub.add_argument(
                "--exploratory",
                action="store_true",
                help="Allow an alternative parquet",
            )


def run(args):
    folder = args.out
    locked = check_lock()
    if args.operation == "screen":
        screen(args.events, folder, args.exploratory)
        return verify_screen(folder)
    if args.operation == "verify" and (folder / "manifest.json").exists():
        verify_screen(folder)
        print(f"Workflow screen verified: {folder}")
        return
    if args.operation == "prepare":
        with fresh(folder) as dest:
            if prepare(dest) != locked["bundle_sha256"]:
                raise ValueError("Prepared files differ from frozen inputs")
    verify_bundle(folder, locked)
    for split in bench.SPLITS:
        verify_run(folder, split)
    if args.operation == "run":
        if args.split == "heldout_test":
            from scripts.loan_preflight import dev_check

            dev_check(folder)
        replay(folder, args.split, args.external)
        verify_run(folder, args.split)
    print(f"{locked['version']} verified: {folder}")
