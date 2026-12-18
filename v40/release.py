"""Release, independent replay and explicit opt-in evaluation."""

from argparse import Namespace
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from src.loan_v3 import common as c
from v39 import release as old

from . import HOME, PLAN, VERSION, benchmark, learning, view, workflow
from . import provenance as pv

BASE = c.ROOT / "results/loan/workflow_v40"
LOCK = HOME / "lock.json"
ZIP = c.ROOT / "archive/bpic2017-workflow-v4.0.zip"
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
        raise ValueError("Need trusted external v4.0 lock digest")
    if inputs() != c.read(LOCK) or PLAN != c.read(HOME / "protocol.json"):
        raise ValueError("Release drift")
    workflow.check_catalog()
    return pin


def freeze():
    c.dump(LOCK, inputs())
    return check(lf(LOCK))


def package(pin, output=ZIP):
    check(pin)
    locked = c.read(LOCK)["sources_lf"] | {"v40/lock.json": pin}
    docs = set(c.read(old.old.old.HOME / "documents.json")) | {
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
    body = old.old.old.pack(files)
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
        raise ValueError("Keep v4.0 results separate")


def save_workflow(dest, logs, digest, models=None, manifest=None):
    body = workflow.run(logs, digest, manifest, models)
    for name, data in body.items():
        (c.dump if name.endswith(".json") else c.write_rows)(dest / name, data)
    (dest / "review.html").write_bytes(view.page(logs, body))
    return body


def screen(args, pin):
    separate(args.output)
    if args.input_sha256 == c.CONFIG["official_sha256"]:
        raise ValueError("Use heldout-test with exclusions")
    logs = old.workflow.read(args.log, args.input_sha256)
    if args.cmd == "receipt":
        with c.fresh(args.output) as dest:
            c.dump(
                dest / "receipt.json",
                pv.receipt(logs, args.export_id, args.input_sha256, args.coverage_ref),
            )
        return {"receipt": c.digest(args.output / "receipt.json")}
    manifest = pv.load_receipt(args.receipt, args.receipt_sha256)

    def build(dest):
        models = None
        if args.neural:
            events = {cid: old.workflow.observations(x) for cid, x in logs.items()}
            models = learning.models_for(
                old.old.dev(), events, args.input_sha256 == c.CONFIG["dev_sha256"]
            )
        body = save_workflow(dest, logs, args.input_sha256, models, manifest)
        c.seal(
            dest,
            "screen-v40",
            source=pin,
            input_hash=args.input_sha256,
            neural=args.neural,
            receipt=args.receipt_sha256,
        )
        return body["summary.json"]

    return old.publish(args.output, build, args.cmd == "verify-screen")


def baseline(args, official, verify):
    if official:
        path = args.root / "baseline39"
        separate(path)
        # Recover an interrupted run only by independently replaying existing results.
        old.run(
            Namespace(**(vars(args) | {"root": path})),
            PLAN["baseline"],
            True,
            verify or (path / "heldout_test").exists(),
        )
        folder = path / "heldout_test"
    else:
        folder = old.BASE / "dev"
        c.check_sha(folder / "manifest.json", PLAN["dev_manifest_v39"])
    data = c.read(folder / "manifest.json")
    if data["source"] != PLAN["baseline"]:
        raise ValueError("Wrong v3.9 results")
    c.verify(folder, "experiment-v39", data["files"])
    return folder, data


def paired(folder, records):
    """Compare only controls with the same predicates, on identical traces."""
    previous = {(x["case"], x["channel"]): x for x in c.lines(folder / "records.jsonl")}
    shared = sorted(set(old.workflow.catalog()) - set(PLAN["extended"]))
    out = {}
    for x in records:
        y = previous.pop((x["case"], x["channel"]))
        group = out.setdefault(
            x["channel"],
            {"same_trace_label": 0, "pairs": 0, "supported_v39": 0, "supported_v40": 0},
        )
        for k in shared:
            group["pairs"] += 1
            group["same_trace_label"] += int(
                x["rules"][k]["status"] == y["rules"][k]["status"]
            )
            for name, z in (("supported_v39", y), ("supported_v40", x)):
                group[name] += int(z["rules"][k]["supported"] in benchmark.CLAIMS)
    if previous:
        raise ValueError("Incomplete paired cohort")
    return {"codes": shared, "channels": out}


def run(args, pin, official, verify):
    separate(args.root)
    workflow.check_catalog(args.upstream)
    logs, sample, digest = old.dataset(args, official)
    dev = old.old.dev()
    events, dropped = old.experiment.cohort(dev, logs, not official)
    selected = {cid: logs[cid] for cid in events}
    sample = sample | {
        "shifted_aliases_removed": dropped,
        "evaluated_cases": len(events),
    }
    folder, data = baseline(args, official, verify)
    if data["sample"] != sample or data["input_hash"] != digest:
        raise ValueError("Unmatched baseline")

    def build(dest):
        models = learning.models_for(dev, events, not official)
        body = save_workflow(dest, selected, digest, models)
        comparison = paired(folder, body["records.jsonl"])
        c.dump(dest / "comparison.json", comparison)
        with (dest / "ledger.jsonl").open("x", encoding="utf8", newline="\n") as ledger:
            stress = benchmark.evaluate(selected, ledger, body["records.jsonl"])
        c.dump(dest / "stress.json", stress)
        retrieval = learning.evaluate(dev, events, not official)
        c.dump(dest / "retrieval.json", retrieval)
        c.seal(
            dest,
            "experiment-v40",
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
            "views": stress["views"],
            "metrics": c.digest(dest / "stress.json"),
            "clean": stress["scenarios"]["clean"]["all"],
        }

    return old.publish(args.root / sample["split"], build, verify)


def preflight(args, pin):
    check(pin)
    previous = old.preflight(
        Namespace(root=old.BASE, encoder=args.encoder, upstream=args.upstream),
        PLAN["baseline"],
    )
    if previous["status"] != "PASS":
        raise ValueError("v3.9 preflight failed")
    r = run(args, pin, False, True)
    if (
        r["sample"]["evaluated_cases"],
        r["workflow"]["events"],
        r["workflow"]["rules"],
        r["scenarios"],
    ) != (125, 4800, 25, 136):
        raise ValueError("Development design changed")
    return {
        "status": "PASS",
        "version": VERSION,
        "source": pin,
        "dev_only": True,
        "scenarios": r["scenarios"],
        "v39": previous["status"],
        "metrics": r["metrics"],
    }
