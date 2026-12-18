"""Local-only study CLI."""

from argparse import ArgumentParser
from pathlib import Path

from src.loan_v3 import common as c

from . import release as r
from . import study as s


def parser():
    cmd = ArgumentParser()
    cmd.add_argument("--lock-sha256", required=True)
    cmd.add_argument("--folder", type=Path, default=s.BASE)
    subs = cmd.add_subparsers(required=True, dest="cmd")
    for name in (
        "check",
        "package",
        "prepare",
        "verify",
        "adjudicate",
        "seal",
        "score",
    ):
        p = subs.add_parser(name)
        if name in ("verify", "adjudicate", "seal", "score"):
            p.add_argument("--design-sha256", required=True)
        if name == "adjudicate":
            p.add_argument("--absent-reader", choices=s.READERS)
        if name == "seal":
            p.add_argument("--judge-withdrawn", action="store_true")
        if name == "score":
            p.add_argument("--gold-sha256", required=True)
            p.add_argument("--withdrawn", nargs="+", choices=s.PEOPLE, default=[])
    return cmd


def execute(args):
    pin = r.check(args.lock_sha256)
    if args.cmd == "check":
        return {"status": "PASS"}
    if args.cmd == "package":
        return r.package(pin)
    path = args.folder
    r.engine.separate(path)
    if any(
        path.resolve().is_relative_to(x.resolve())
        for x in (s.old.BASE, s.HOME, r.engine.BASE)
    ):
        raise ValueError("Keep pilot outputs separate")
    logs = r.engine.old.old.dataset(args, False)[0]
    if args.cmd == "prepare":
        return s.prepare(path, logs, pin)
    d = s.verify(path, pin, args.design_sha256)
    if d != s.design(logs, pin):
        raise ValueError("Study replay mismatch")
    if args.cmd == "verify":
        return {"study": s.ID, "status": "PASS", "questions": len(d["predictions"])}
    if args.cmd == "adjudicate":
        return s.adjudicate(path, d, args.absent_reader)
    if args.cmd == "seal":
        return s.seal(path, d, args.judge_withdrawn)
    if args.cmd == "score":
        return s.score(path, d, args.gold_sha256, args.withdrawn)
    raise ValueError("Unknown operation")


if __name__ == "__main__":
    print(c.encode(execute(parser().parse_args())))
