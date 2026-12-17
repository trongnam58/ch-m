"""Command line for paired research runs and the offline pilot."""

import argparse
from pathlib import Path

from src.loan_v3 import common as c
from src.loan_v3 import experiment
from src.loan_v32.storage import fresh

from . import benchmark, comparators, study
from . import release as r


def parser():
    p = argparse.ArgumentParser(prog="python -m v38")
    p.add_argument("--lock-sha256", required=True)
    p.add_argument("--root", type=Path, default=r.BASE)
    p.add_argument("--upstream", type=Path, default=comparators.DEFAULT)
    p.add_argument("--encoder", type=Path, default=experiment.DEFAULT_ENCODER)
    p.add_argument("--profile", choices=["smoke", "dev", "full"], default="dev")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in (
        "check",
        "package",
        "workflow",
        "verify-workflow",
        "benchmark",
        "verify",
        "speed",
        "preflight",
    ):
        sub.add_parser(name)
    for name in ("screen", "verify-screen"):
        h = sub.add_parser(name)
        h.add_argument("--log", type=Path, required=True)
        h.add_argument("--input-sha256", required=True)
        h.add_argument("--output", type=Path, required=True)
        h.add_argument("--neural", action="store_true")
    for name in ("heldout-test", "verify-heldout"):
        h = sub.add_parser(name)
        h.add_argument("--review-protocols", type=Path, nargs=2, required=True)
    for name in ("prepare", "adjudicate", "seal", "score"):
        h = sub.add_parser("human-" + name)
        h.add_argument("--study", type=Path, required=True)
        if name == "prepare":
            h.add_argument("--protocol-id", required=True)
            h.add_argument("--reviewers", nargs="+", required=True)
            h.add_argument("--references", nargs=3, required=True)
            h.add_argument("--size", type=int, default=18)
        else:
            h.add_argument("--design-sha256", required=True)
            if name == "score":
                h.add_argument("--gold-sha256", required=True)
    return p


def human(args, pin):
    folder = args.study
    r.separate(folder)
    forms = folder / "forms"
    responses = folder / "references"
    adjudication = folder / "adjudication"
    if args.cmd == "human-prepare":
        with fresh(folder) as dest:
            digest = study.prepare(
                dest / "forms",
                pin,
                r.dev(),
                comparators.upstream(args.upstream),
                args.reviewers,
                args.references,
                args.size,
                args.protocol_id,
            )
            (dest / "references").mkdir()
            (dest / "participants").mkdir()
        return {"design_sha256": digest}
    design = study.load(forms, pin, args.design_sha256)
    if args.cmd == "human-adjudicate":
        return {"disagreements": study.reference(design, responses, adjudication, True)}
    gold = study.reference(design, responses, adjudication)
    target = folder / "gold.json"
    if args.cmd == "human-seal":
        c.dump(target, gold)
        return {"gold_sha256": c.digest(target)}
    if gold != c.read(c.check_sha(target, args.gold_sha256)):
        raise ValueError("Pilot references changed")
    result = study.score(design, folder / "participants", gold)
    with fresh(folder / "report") as dest:
        c.dump(dest / "summary.json", result)
        c.seal(
            dest,
            "pilot-v38",
            source=pin,
            design=args.design_sha256,
            gold=args.gold_sha256,
            responses={
                i: c.digest(folder / "participants" / (i + ".json"))
                for i in design["forms"]
                if i not in design["references"]
            },
        )
    return result


def execute(args):
    pin = r.check(args.lock_sha256)
    cmd = args.cmd
    if cmd == "check":
        return {"status": "PASS", "source": pin}
    if cmd == "package":
        return r.package(pin)
    if cmd.startswith("human-"):
        return human(args, pin)
    r.separate(args.root)
    if cmd in ("screen", "verify-screen"):
        if args.input_sha256 == c.CONFIG["official_sha256"]:
            raise ValueError("Use heldout-test for the reserved benchmark")
        logs = r.m.load(args.log, args.input_sha256)
        sample = {
            "split": "screen",
            "semantic": comparators.similarities(args.encoder) if args.neural else None,
        }
        return r.run(
            args.output,
            logs,
            args.input_sha256,
            pin,
            sample,
            verify=cmd == "verify-screen",
        )
    if cmd == "preflight":
        return r.preflight(args, pin)
    if cmd == "speed":
        with fresh(args.root / "dev/speed") as dest:
            values = benchmark.profile_cost(r.dev(), r.controls(args))
            c.dump(dest / "timing.json", values)
            c.seal(dest, "timing-v38", source=pin, input_hash=c.CONFIG["dev_sha256"])
        return values
    if cmd in ("heldout-test", "verify-heldout"):
        r.preflight(args, pin)
        logs, sample = r.reserved(args.review_protocols)
        return r.run(
            args.root / "heldout_test",
            logs,
            c.CONFIG["official_sha256"],
            pin,
            sample,
            r.controls(args),
            "full",
            cmd == "verify-heldout",
        )
    return r.development(
        args,
        pin,
        "workflow" if cmd.endswith("workflow") else "benchmark",
        cmd.startswith("verify"),
    )


if __name__ == "__main__":
    print(c.encode(execute(parser().parse_args())))
