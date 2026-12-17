"""Coordinator-only lineage. Review packets continue to use the locked blind v3.5 schema."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from src.loan_v3 import common
from src.loan_v32.storage import fresh
from src.loan_v35 import study as prior

from . import VERSION, release, workflow


def prepare(args):
    pin = release.check(args.lock_sha256)
    release.separate(args.out)
    if not args.receipt_sha256 or not args.events or not args.batch:
        raise ValueError(
            "Supply independent receipt SHA-256, original events and batch"
        )
    root = args.queue.parents[2]
    if args.queue.resolve() != (
        root / workflow.QUEUE
    ).resolve() or args.out.resolve().is_relative_to(root.resolve()):
        raise ValueError("Use the original workflow queue and a separate study folder")

    def authenticate():
        return workflow.authenticated(
            root, args.events, pin, args.batch, args.cohort, args.receipt_sha256
        )

    receipt = authenticate()
    with fresh(args.out) as draft:
        temp = draft / "packets"
        with redirect_stdout(StringIO()):
            prior.prepare(type(args)(**(vars(args) | {"out": temp})))
        design = common.read(temp / "design.json")
        if (
            design["queue_sha256"] != receipt["queue_sha256"]
            or authenticate() != receipt
        ):
            raise ValueError("Queue changed while preparing study")
        design["lineage"] = {
            "version": VERSION,
            "receipt_sha256": args.receipt_sha256,
            "receipt": receipt,
        }
        common.dump(draft / "design.json", design)
        common.dump(draft / "design.sha256", common.digest(draft / "design.json"))
        for entry in temp.iterdir():
            if entry.name not in ("design.json", "design.sha256"):
                entry.rename(draft / entry.name)
        (temp / "design.sha256").unlink()
        (temp / "design.json").unlink()
        temp.rmdir()
    return {
        "status": "PASS",
        "design_sha256": common.digest(args.out / "design.json"),
        "applications": design["applications"],
    }


def continuation(args):
    pin = release.check(args.lock_sha256)
    design = common.read(
        common.check_sha(args.study / "design.json", args.design_sha256)
    )
    lineage = design.get("lineage", {})
    receipt = lineage.get("receipt", {})
    if (
        lineage.get("version") != VERSION
        or receipt.get("lock") != pin
        or not lineage.get("receipt_sha256")
        or receipt.get("queue_sha256") != design["queue_sha256"]
        or receipt.get("cohort") != design["cohort"]
    ):
        raise ValueError("Design is not bound to a verified v3.7 review batch")
    handler = {
        "human-adjudicate": prior.adjudicate,
        "human-seal": prior.seal,
        "human-reveal": prior.reveal,
        "human-score": prior.score,
        "human-finalize": prior.finalize,
    }[args.command]
    if not hasattr(args, "out"):
        handler(args)
        return {"status": "PASS", "command": args.command}
    release.separate(args.out)
    proof = args.out.with_name(args.out.name + ".lineage.json")
    if proof.exists():
        raise ValueError("Output lineage receipt already exists")
    with redirect_stdout(StringIO()):
        handler(args)
    digest = common.digest(args.out)
    common.dump(
        proof,
        {
            "lineage": lineage,
            "design_sha256": args.design_sha256,
            "report_sha256": digest,
            "final": common.read(args.out)["final"],
        },
    )
    return {
        "status": "PASS",
        "report_sha256": digest,
        "lineage_sha256": common.digest(proof),
    }


def options(sub):
    p = sub("human-prepare", prepare)
    p.add_argument("--queue", type=Path, required=True)
    p.add_argument("--events", type=Path)
    p.add_argument("--receipt-sha256")
    p.add_argument("--batch")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--reviewers", nargs="+", required=True)
    p.add_argument("--references", nargs=2, required=True)
    p.add_argument("--adjudicator", required=True)
    p.add_argument("--budget-seconds", type=int, default=1800)
    p.add_argument("--seed", default=VERSION)
    p.add_argument("--baseline", choices=("raw",), default="raw")
    p.add_argument("--cohort", choices=("natural", "challenge"), default="natural")
    for name in (
        "human-adjudicate",
        "human-seal",
        "human-reveal",
        "human-score",
        "human-finalize",
    ):
        p = sub(name, continuation)
        p.add_argument("--study", type=Path, required=True)
        p.add_argument("--design-sha256", required=True)
        if name in ("human-reveal", "human-score", "human-finalize"):
            p.add_argument("--gold-sha256", required=True)
        if name == "human-finalize":
            p.add_argument("--provisional", type=Path, required=True)
            p.add_argument("--provisional-sha256", required=True)
            p.add_argument("--review-answers-sha256", required=True)
        if name in ("human-score", "human-finalize"):
            p.add_argument("--allocation-sha256", required=True)
            p.add_argument("--out", type=Path, required=True)
