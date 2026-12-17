"""Pin the complete historical chain. Rebuild outputs from inputs on verification."""

from argparse import Namespace
from collections import Counter
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pandas as pd

from src.loan_v3 import common as c
from src.loan_v3 import d4
from src.loan_v32.storage import fresh
from v37 import release as old

from . import HOME, PLAN, VERSION, benchmark, comparators, oracle, workflow
from . import model as m

BASE = c.ROOT / "results/loan/workflow_v38"
LOCK = HOME / "lock.json"
ARCHIVE = c.ROOT / "archive/bpic2017-workflow-v3.8.zip"
OFFICIAL = old.baseline.frozen.baseline.v2.ARCHIVE_LOG


def inputs():
    old.check(PLAN["baseline"])
    files = {
        p
        for p in HOME.rglob("*")
        if p.suffix in {".py", ".json", ".html"} and p != LOCK
    } | {old.LOCK}
    if any(p.is_symlink() or not p.resolve().is_relative_to(c.ROOT) for p in files):
        raise ValueError("Unexpected release source")
    return {
        "version": VERSION,
        "baseline": PLAN["baseline"],
        "sources_lf": c.read(old.LOCK)["sources_lf"]
        | {p.relative_to(c.ROOT).as_posix(): old.lf(p) for p in sorted(files)},
    }


def check(pin):
    if not pin or LOCK.is_symlink() or not LOCK.is_file() or old.lf(LOCK) != pin:
        raise ValueError("Expected external v3.8 lock SHA-256")
    if c.read(LOCK) != inputs() or PLAN != c.read(HOME / "protocol.json"):
        raise ValueError("Source or protocol drift")
    return pin


def freeze():
    c.dump(LOCK, inputs())
    return check(old.lf(LOCK))


def package(pin, output=ARCHIVE):
    check(pin)
    sources = c.read(LOCK)["sources_lf"] | {"v38/lock.json": pin}
    files = {}
    for name in (
        set(sources) | set(c.read(old.HOME / "documents.json")) | {"v38/README.md"}
    ):
        path = c.ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(c.ROOT):
            raise ValueError("Unsafe archive input")
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if name in sources and sha256(data).hexdigest() != sources[name]:
            raise ValueError("Source changed while packaging")
        files[name] = data
    body = old.pack(dict(sorted(files.items())))
    digest = sha256(body).hexdigest()
    with ZipFile(BytesIO(body)) as z:
        if z.testzip() or set(z.namelist()) != files.keys():
            raise ValueError("Failed zip validation")
    output.parent.mkdir(parents=True, exist_ok=True)
    for path, data in [
        (output, body),
        (output.with_suffix(".zip.sha256"), f"{digest}  {output.name}\n".encode()),
    ]:
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError("Existing archive differs")
        else:
            with path.open("xb") as f:
                f.write(data)
    return {"sha256": digest, "files": len(files)}


def separate(root):
    old.separate(root)
    if any(root.resolve().is_relative_to(p.resolve()) for p in (old.BASE, HOME)):
        raise ValueError("Cannot write into baseline or code")


def dev():
    return m.load(d4.DEV_LOG, c.CONFIG["dev_sha256"])


def masked_id(rows):
    """Complete traces have unique instants. Encode equality without literal IDs."""
    handles = {}

    def alias(v):
        return None if v is None else handles.setdefault(v, len(handles))

    return c.key(
        [
            (e.time, e.act, e.life, alias(e.eid), alias(e.offer))
            for e in sorted(rows, key=m.chronological)
        ]
    )


def reserved(packets):
    """Explicitly opted in. Never used by dev, packaging, preflight or human pilot."""
    exclusions = d4.source_exclusions(packets)
    prior = dev()
    exclusions.update(prior)
    seen = {masked_id(rows) for rows in prior.values()}
    path = c.check_sha(OFFICIAL, c.CONFIG["official_sha256"])
    all_ids = set(
        pd.read_parquet(path, columns=[d4.CASE])[d4.CASE].dropna().astype(str)
    )
    cfg = PLAN["reserved"]
    ids = sorted(all_ids - exclusions, key=lambda x: c.key(cfg["seed"], x))[
        : cfg["size"]
    ]
    if len(ids) != cfg["size"] or exclusions.intersection(ids):
        raise ValueError("Invalid reserved sample")
    data = m.load(path, c.CONFIG["official_sha256"], ids)
    included = {}
    excluded = Counter()
    for cid, events in data.items():
        try:
            oracle.evidence(events, either=True)
        except ValueError as e:
            excluded[str(e)] += 1
            continue
        sig = masked_id(events)
        if sig in seen:
            excluded["Duplicate masked trace"] += 1
            continue
        seen.add(sig)
        included[cid] = events
    if not included:
        raise ValueError("No reference-eligible traces")
    return included, {
        "sampled": len(ids),
        "ids_digest": c.key(ids),
        "excluded": dict(excluded),
        "eligible": len(included),
    }


def controls(args):
    return comparators.methods(
        comparators.upstream(args.upstream), comparators.similarities(args.encoder)
    )


def build(dest, logs, source, pin, sample, methods=None, profile=None):
    if methods is not None:
        with (dest / "ledger.jsonl").open("x", encoding="utf8", newline="\n") as ledger:
            result = benchmark.evaluate(logs, methods, profile, ledger)
        c.dump(dest / "metrics.json", result)
        headline = {
            "scenarios": len(result["scenarios"]),
            "views": result["views"],
            "paired": result["paired"],
        }
    else:
        if sample.get("split") == "screen":
            artifacts = workflow.screen(logs, source, sample.get("semantic"))
        else:
            artifacts = workflow.workflow(logs, source)
        for name, body in artifacts.items():
            (c.dump if name.endswith(".json") else c.write_rows)(dest / name, body)
        headline = artifacts["summary.json"]
    c.seal(
        dest,
        "v38-benchmark" if methods is not None else "v38-workflow",
        source=pin,
        population=sample,
        input_hash=source,
        plan=c.key(PLAN),
        profile=profile,
    )
    return headline


def run(folder, logs, source, pin, sample, methods=None, profile=None, verify=False):
    from tempfile import TemporaryDirectory

    separate(folder)
    if not verify:
        with fresh(folder) as dest:
            return build(dest, logs, source, pin, sample, methods, profile)
    with TemporaryDirectory() as tmp:
        from pathlib import Path

        dest = Path(tmp)
        headline = build(dest, logs, source, pin, sample, methods, profile)
        expected = c.read(dest / "manifest.json")
        actual = c.verify(folder, expected["kind"], expected["files"])
        if c.encode(actual) != c.encode(expected):
            raise ValueError("Replay mismatch")
        return headline


def development(args, pin, task, verify=False):
    logs = dev()
    if len(logs) != 125 or sum(map(len, logs.values())) != 4800:
        raise ValueError("Dev drift")
    profile = None if task == "workflow" else args.profile
    folder = args.root / "dev" / (profile or task)
    return run(
        folder,
        logs,
        c.CONFIG["dev_sha256"],
        pin,
        {"split": "dev", "n": len(logs)},
        controls(args) if profile else None,
        profile,
        verify,
    )


def preflight(args, pin):
    check(pin)
    if args.profile == "smoke":
        raise ValueError("Need at least one complete development seed")
    if (
        old.preflight(Namespace(root=old.BASE, encoder=args.encoder), PLAN["baseline"])[
            "status"
        ]
        != "PASS"
    ):
        raise ValueError("Baseline replay failed")
    screen = development(args, pin, "workflow", True)
    metrics = development(args, pin, "benchmark", True)
    return {
        "status": "PASS",
        "version": VERSION,
        "lock": pin,
        "dev_only": True,
        "applications": screen["applications"],
        **metrics,
    }
