"""BPIC2017 v3.7. Use an external lock fingerprint on every run."""

import argparse
import sys
from pathlib import Path

from src.loan_v3 import common, experiment
from src.loan_v36 import PROTOCOL as prior

from . import release, study, workflow


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def sub(name, handler):
        p = commands.add_parser(name, allow_abbrev=False)
        p.add_argument("--lock-sha256", required=True)
        p.set_defaults(handler=handler)
        return p

    for name in ("prepare", "run", "verify", "preflight"):
        p = sub(name, release.execute)
        p.add_argument("--root", type=Path, default=release.BASE)
        p.add_argument("--encoder", type=Path, default=experiment.DEFAULT_ENCODER)
        if name != "preflight":
            p.add_argument("--split", choices=("dev", "heldout_test"), default="dev")
            p.add_argument("--events", type=Path)
            p.add_argument("--exclude-protocol", type=Path, action="append", default=[])
    for name in ("workflow", "screen", "verify-screen", "verify-workflow"):
        p = sub(name, workflow.report)
        p.add_argument("--events", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--encoder", type=Path)
        if name == "workflow":
            p.add_argument("--batch", required=True)
            p.add_argument(
                "--cohort", choices=("natural", "challenge"), default="natural"
            )
        if name == "verify-workflow":
            p.add_argument("--receipt-sha256", required=True)
    sub("package", lambda args: release.archive(args.lock_sha256))
    study.options(sub)
    try:
        if argv and argv[0] in {"review-step", "limits", "queue", "recheck"}:
            pin = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
            pin.add_argument("--lock-sha256", required=True)
            args, rest = pin.parse_known_args(argv)
            release.check(args.lock_sha256)
            from scripts.run_loan_v35 import main as shared

            return shared([*rest, "--lock-sha256", prior["baseline_v35"]])
        args = parser.parse_args(argv)
        print(common.encode(args.handler(args)))
        return 0
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        OSError,
        ImportError,
        OverflowError,
        AssertionError,
    ) as exc:
        print(common.encode({"status": "FAIL", "error": str(exc)}), file=sys.stderr)
        return 1
