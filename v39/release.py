"""Self-verifying development and explicitly separated reserved evaluations."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from src.loan_v3 import common as c
from src.loan_v3 import d4
from src.loan_v32.storage import fresh
from v38 import release as old

from . import HOME, PLAN, VERSION, experiment, learning, workflow

BASE = c.ROOT / "results/loan/workflow_v39"
LOCK = HOME / "lock.json"
ZIP = c.ROOT / "archive/bpic2017-workflow-v3.9.zip"
lf = old.old.lf


def inputs():
    old.check(PLAN["baseline"])
    files = {
        p
        for p in HOME.rglob("*")
        if p.suffix in {".py", ".html", ".json"} and p != LOCK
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
        raise ValueError("Need trusted external v3.9 lock digest")
    if inputs() != c.read(LOCK) or PLAN != c.read(HOME / "protocol.json"):
        raise ValueError("Release drift")
    workflow.catalog()
    return pin


def freeze():
    c.dump(LOCK, inputs())
    return check(lf(LOCK))


def package(pin, output=ZIP):
    check(pin)
    locked = c.read(LOCK)["sources_lf"] | {"v39/lock.json": pin}
    docs = set(c.read(old.old.HOME / "documents.json")) | {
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
    body = old.old.pack(files)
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
        raise ValueError("Keep v3.9 results separate")


def publish(path, builder, verify):
    separate(path)
    if not verify:
        with fresh(path) as dest:
            return builder(dest)
    with TemporaryDirectory() as temp:
        tmp = Path(temp)
        result = builder(tmp)
        expected = c.read(tmp / "manifest.json")
        if c.encode(c.verify(path, expected["kind"], expected["files"])) != c.encode(
            expected
        ):
            raise ValueError("Replay mismatch")
        return result


def save_workflow(dest, logs, digest, models=None):
    from .view import page

    body = workflow.run(logs, digest, models)
    for name, data in body.items():
        (c.dump if name.endswith(".json") else c.write_rows)(dest / name, data)
    (dest / "review.html").write_bytes(page(logs, body))
    return body["summary.json"]


def screen(args, pin):
    if args.input_sha256 == c.CONFIG["official_sha256"]:
        raise ValueError("Use heldout-test with exclusion protocols")
    logs = workflow.read(args.log, args.input_sha256)

    def build(dest):
        models = None
        if args.neural:
            observed = {cid: workflow.observations(rows) for cid, rows in logs.items()}
            models = learning.models_for(
                old.dev(), observed, args.input_sha256 == c.CONFIG["dev_sha256"]
            )
        report = save_workflow(dest, logs, args.input_sha256, models)
        c.seal(
            dest,
            "screen-v39",
            source=pin,
            input_hash=args.input_sha256,
            neural=args.neural,
        )
        return report

    return publish(args.output, build, args.cmd == "verify-screen")


def frozen_results():
    base = old.BASE / "dev/full"
    files = {
        "metrics.json": PLAN["dev_v38_metrics"],
        "ledger.jsonl": PLAN["dev_v38_ledger"],
    }
    manifest = c.verify(base, "v38-benchmark", files)
    if (
        manifest["source"] != PLAN["baseline"]
        or manifest["files"] != files
        or manifest["profile"] != "full"
        or manifest["input_hash"] != c.CONFIG["dev_sha256"]
    ):
        raise ValueError("Restore the exact frozen full development results")
    return c.read(base / "metrics.json")


def dataset(args, official):
    if not official:
        return (
            workflow.read(d4.DEV_LOG, c.CONFIG["dev_sha256"]),
            {"split": "dev"},
            c.CONFIG["dev_sha256"],
        )
    kept, design = old.reserved(args.review_protocols)
    digest = c.CONFIG["official_sha256"]
    return (
        workflow.read(old.OFFICIAL, digest, set(kept)),
        design
        | {
            "split": "heldout_test",
            "exclusions": sorted(c.digest(p) for p in args.review_protocols),
        },
        digest,
    )


def run(args, pin, official, verify):
    logs, design, digest = dataset(args, official)
    dev = old.dev()
    events, dropped = experiment.cohort(dev, logs, not official)
    selected = {cid: logs[cid] for cid in events}
    design = design | {
        "shifted_aliases_removed": dropped,
        "evaluated_cases": len(events),
    }

    def build(dest):
        screen_report = save_workflow(dest, selected, digest)
        # Reuse the frozen seven-method dev comparison only after external hash checks.
        # Reserved arms always rerun on the exact same independently selected cases.
        if official:
            with (dest / "comparison.jsonl").open(
                "x", encoding="utf8", newline="\n"
            ) as ledger:
                original = old.benchmark.evaluate(
                    events, old.controls(args), "full", ledger
                )
        else:
            original = frozen_results()
        c.dump(dest / "comparison.json", original)
        with (dest / "ledger.jsonl").open("x", encoding="utf8", newline="\n") as ledger:
            direct = experiment.stress(events, "full", ledger)
            paths = experiment.bridges(selected, ledger)
        experiment.compare_baseline(direct, original)
        retrieval = learning.evaluate(dev, events, not official)
        c.dump(dest / "decision_paths.json", paths)
        c.dump(dest / "stress.json", direct)
        c.dump(dest / "retrieval.json", retrieval)
        c.seal(
            dest,
            "experiment-v39",
            source=pin,
            input_hash=digest,
            sample=design,
            baseline=PLAN["baseline"],
            plan=c.key(PLAN),
        )
        return {
            "sample": design,
            "workflow": screen_report,
            "scenarios": len(direct["scenarios"]),
            "views": direct["views"],
            "sql_disagreements": paths["sql_disagreements"],
            "retrieval": retrieval["all"],
            "metrics": c.digest(dest / "stress.json"),
        }

    return publish(args.root / design["split"], build, verify)


def preflight(args, pin):
    from argparse import Namespace

    check(pin)
    previous = old.preflight(
        Namespace(
            root=old.BASE, encoder=args.encoder, upstream=args.upstream, profile="dev"
        ),
        PLAN["baseline"],
    )
    if previous["status"] != "PASS":
        raise ValueError("v3.8 preflight failed")
    result = run(args, pin, False, True)
    if (
        result["sample"]["evaluated_cases"] != 125
        or result["scenarios"] != 301
        or result["workflow"]["events"] != 4800
    ):
        raise ValueError("Wrong development population")
    return {
        "status": "PASS",
        "version": VERSION,
        "source": pin,
        "dev_only": True,
        "scenarios": result["scenarios"],
        "v38": previous["status"],
        "metrics": result["metrics"],
    }
