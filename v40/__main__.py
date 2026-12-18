"""The heldout entry point is opt-in, never part of development verification."""

from argparse import ArgumentParser
from pathlib import Path

from src.loan_v3 import common as c
from src.loan_v3 import experiment
from v38 import comparators

from . import release as r
from . import study


def parser():
    cli = ArgumentParser(prog="python -m v40")
    cli.add_argument("--lock-sha256", required=True)
    cli.add_argument("--root", type=Path, default=r.BASE)
    cli.add_argument("--upstream", type=Path, default=comparators.DEFAULT)
    cli.add_argument("--encoder", type=Path, default=experiment.DEFAULT_ENCODER)
    cmds = cli.add_subparsers(dest="cmd", required=True)
    for cmd in ("check", "package", "dev", "verify-dev", "preflight"):
        cmds.add_parser(cmd)
    for cmd in ("screen", "verify-screen", "receipt"):
        p = cmds.add_parser(cmd)
        p.add_argument("--log", type=Path, required=True)
        p.add_argument("--input-sha256", required=True)
        p.add_argument("--output", type=Path, required=True)
        if cmd == "receipt":
            p.add_argument("--export-id", required=True)
            p.add_argument("--coverage-ref")
        else:
            p.add_argument("--neural", action="store_true")
            p.add_argument("--receipt", type=Path)
            p.add_argument("--receipt-sha256")
    for cmd in (
        "human-prepare",
        "verify-study",
        "human-adjudicate",
        "human-seal",
        "human-score",
    ):
        p = cmds.add_parser(cmd)
        p.add_argument("--folder", type=Path, default=study.BASE)
        if cmd != "human-prepare":
            p.add_argument("--design-sha256", required=True)
        if cmd == "human-score":
            p.add_argument("--gold-sha256", required=True)
    for cmd in ("heldout-test", "verify-heldout"):
        p = cmds.add_parser(cmd)
        p.add_argument("--review-protocols", type=Path, nargs=2, required=True)
    return cli


def execute(args):
    pin = r.check(args.lock_sha256)
    if args.cmd == "check":
        return {"status": "PASS", "lock": pin}
    if args.cmd == "package":
        return r.package(pin)
    if args.cmd in ("screen", "verify-screen", "receipt"):
        return r.screen(args, pin)
    if args.cmd.startswith("human-") or args.cmd == "verify-study":
        r.separate(args.folder)
        if args.cmd == "human-prepare":
            return study.prepare(args.folder, r.old.dataset(args, False)[0], pin)
        design = study.verify(args.folder, pin, args.design_sha256)
        if args.cmd == "verify-study":
            if design != study.design(r.old.dataset(args, False)[0], pin):
                raise ValueError("Pilot replay mismatch")
            return {"status": "PASS", "study": study.ID}
        if args.cmd == "human-adjudicate":
            return study.adjudicate(args.folder, design)
        if args.cmd == "human-seal":
            return study.seal(args.folder, design)
        if args.cmd == "human-score":
            return study.score(args.folder, design, args.gold_sha256)
    r.separate(args.root)
    if args.cmd in ("dev", "verify-dev"):
        return r.run(args, pin, False, args.cmd == "verify-dev")
    if args.cmd not in ("preflight", "heldout-test", "verify-heldout"):
        raise ValueError("Unknown command")
    status = r.preflight(args, pin)
    if args.cmd == "preflight":
        return status
    return r.run(args, pin, True, args.cmd == "verify-heldout")


if __name__ == "__main__":
    print(c.encode(execute(parser().parse_args())))
