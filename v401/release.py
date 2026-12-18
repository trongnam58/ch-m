"""Frozen v4.0.1. No official data in dev, tests, preflight or packaging."""

from argparse import Namespace
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from src.loan_v3 import common as c
from v40 import provenance as pv
from v40 import release as old

from . import HOME, PLAN, VERSION, benchmark, cohort, learning, view, workflow

BASE = c.ROOT / "results/loan/workflow_v401"
LOCK = HOME / "lock.json"
ZIP = c.ROOT / "archive/bpic2017-workflow-v4.0.1.zip"
lf = old.lf


def inputs():
    old.check(PLAN["baseline"])
    files = {
        p
        for p in HOME.rglob("*")
        if p.suffix in {".py", ".html", ".json", ".md"} and p != LOCK
    } | {old.LOCK}
    if any(p.is_symlink() or not p.resolve().is_relative_to(c.ROOT) for p in files):
        raise ValueError("Unexpected release path")
    return {
        "version": VERSION,
        "baseline": PLAN["baseline"],
        "sources_lf": c.read(old.LOCK)["sources_lf"]
        | {p.relative_to(c.ROOT).as_posix(): lf(p) for p in sorted(files)},
    }


def check(pin):
    if not pin or not LOCK.is_file() or LOCK.is_symlink() or lf(LOCK) != pin:
        raise ValueError("Need trusted external v4.0.1 lock digest")
    if inputs() != c.read(LOCK) or PLAN != c.read(HOME / "protocol.json"):
        raise ValueError("Release drift")
    workflow.catalog()
    return pin


def freeze():
    c.dump(LOCK, inputs())
    return check(lf(LOCK))


def package(pin, output=ZIP):
    check(pin)
    locked = c.read(LOCK)["sources_lf"] | {"v401/lock.json": pin}
    docs = set(c.read(old.old.old.old.HOME / "documents.json")) | {
        "v38/README.md",
        "v39/README.md",
    }
    files = {}
    for name in sorted(set(locked) | docs):
        path = c.ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(c.ROOT):
            raise ValueError("Unexpected package path")
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if name in locked and sha256(data).hexdigest() != locked[name]:
            raise ValueError("Changed file during build")
        files[name] = data
    body = old.old.old.old.pack(files)
    with ZipFile(BytesIO(body)) as z:
        if z.testzip() or set(z.namelist()) != set(files):
            raise ValueError("Bad archive")
    digest = sha256(body).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    for path, data in (
        (output, body),
        (output.with_suffix(".zip.sha256"), f"{digest}  {output.name}\n".encode()),
    ):
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError("Existing release differs")
        else:
            with path.open("xb") as f:
                f.write(data)
    return {"files": len(files), "sha256": digest}


def separate(path):
    old.separate(path)
    if any(path.resolve().is_relative_to(x.resolve()) for x in (old.BASE, HOME)):
        raise ValueError("Keep v4.0.1 results separate")


def save_workflow(dest, logs, digest, models=None, manifest=None):
    body = workflow.run(logs, digest, manifest, models)
    for name, data in body.items():
        (c.dump if name.endswith(".json") else c.write_rows)(dest / name, data)
    (dest / "review.html").write_bytes(view.page(logs, body))
    return body


def screen(args, pin):
    check(pin)
    separate(args.output)
    if args.input_sha256 == c.CONFIG["official_sha256"]:
        raise ValueError("Use heldout-test with exclusions")
    logs = old.old.workflow.read(args.log, args.input_sha256)
    if args.cmd == "receipt":
        with c.fresh(args.output) as dest:
            c.dump(
                dest / "receipt.json",
                pv.receipt(logs, args.export_id, args.input_sha256, None),
            )
        return {"receipt": c.digest(args.output / "receipt.json")}
    manifest = pv.load_receipt(args.receipt, args.receipt_sha256)

    def build(dest):
        models = None
        if args.neural:
            events = {cid: old.old.workflow.observations(x) for cid, x in logs.items()}
            models = learning.models_for(
                old.old.old.dev(), events, args.input_sha256 == c.CONFIG["dev_sha256"]
            )
        body = save_workflow(dest, logs, args.input_sha256, models, manifest)
        c.seal(
            dest,
            "screen-v401",
            source=pin,
            input_hash=args.input_sha256,
            neural=args.neural,
            receipt=args.receipt_sha256,
        )
        return body["summary.json"]

    return old.old.publish(args.output, build, args.cmd == "verify-screen")


def paired(folder, records):
    """Retain the common v3.9 predicates, naming both new scopes explicitly."""
    result = old.paired(folder, records)
    for channel, group in result["channels"].items():
        group["supported_v401_strict"] = group.pop("supported_v40")
        group["supported_v401_observed"] = sum(
            row["rules"][code]["observed"] in benchmark.CLAIMS
            for row in records
            if row["channel"] == channel
            for code in result["codes"]
        )
    return result


def run(args, pin, official, verify):
    check(pin)
    separate(args.root)
    workflow.catalog(args.upstream)
    if official:
        if args.cmd not in ("heldout-test", "verify-heldout"):
            raise ValueError("Explicit opt-in required")
        stamp = cohort.verify(args.review_protocols, args.commitment_sha256)
    logs, sample, digest = old.old.dataset(args, official)
    if official and sample.get("ids_digest") != stamp["ids_digest"]:
        raise ValueError("Reserved sample changed")
    dev = old.old.old.dev()
    events, dropped = old.old.experiment.cohort(dev, logs, not official)
    selected = {cid: logs[cid] for cid in events}
    sample = sample | {
        "shifted_aliases_removed": dropped,
        "evaluated_cases": len(events),
    }
    if official:
        sample["commitment_sha256"] = args.commitment_sha256
    folder, data = old.baseline(args, official, verify)
    expected = {k: v for k, v in sample.items() if k != "commitment_sha256"}
    if data["sample"] != expected or data["input_hash"] != digest:
        raise ValueError("Unmatched v3.9 cohort")

    def build(dest):
        models = learning.models_for(dev, events, not official)
        body = save_workflow(dest, selected, digest, models)
        comparison = paired(folder, body["records.jsonl"])
        c.dump(dest / "comparison.json", comparison)
        with (dest / "ledger.jsonl").open("x", encoding="utf8", newline="\n") as ledger:
            stress = benchmark.evaluate(selected, ledger)
        c.dump(dest / "stress.json", stress)
        c.dump(dest / "retrieval.json", learning.evaluate(dev, events, not official))
        if not official:
            c.dump(
                dest / "regressions.json",
                benchmark.regressions(selected, old.BASE / "dev/ledger.jsonl"),
            )
        check(pin)
        c.seal(
            dest,
            "experiment-v401",
            source=pin,
            input_hash=digest,
            sample=sample,
            baseline=PLAN["baseline"],
            baseline_outputs=c.key(data),
            plan=c.key(PLAN),
        )
        return {
            "sample": sample,
            "workflow": body["summary.json"],
            "scenarios": len(stress["scenarios"]),
            "views": stress["unique_views"],
            "metrics": c.digest(dest / "stress.json"),
        }

    result = old.old.publish(args.root / sample["split"], build, verify)
    return (
        result
        if verify
        else {"status": "WRITTEN_PENDING_REPLAY", "split": sample["split"]}
    )


def preflight(args, pin):
    check(pin)
    previous = old.preflight(
        Namespace(root=old.BASE, encoder=args.encoder, upstream=args.upstream),
        PLAN["baseline"],
    )
    if previous["status"] != "PASS":
        raise ValueError("v4.0 preflight failed")
    r = run(args, pin, False, True)
    if (
        r["sample"]["evaluated_cases"],
        r["workflow"]["events"],
        r["workflow"]["rules"],
        r["scenarios"],
    ) != (125, 4800, 22, 136):
        raise ValueError("Development design changed")
    return {
        "status": "PASS",
        "version": VERSION,
        "source": pin,
        "dev_only": True,
        "scenarios": r["scenarios"],
        "v40": previous["status"],
        "metrics": r["metrics"],
    }
