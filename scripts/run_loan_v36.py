"""BPIC2017 v3.6 offline evaluation with a required external digest."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.loan_v3 import common, experiment
from src.loan_v36 import PROTOCOL, release, workflow


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in (
        "prepare",
        "run",
        "verify",
        "preflight",
        "workflow",
        "screen",
        "verify-screen",
    ):
        p = commands.add_parser(name)
        p.add_argument("--lock-sha256", required=True)
        if name in ("workflow", "screen", "verify-screen"):
            p.add_argument("--events", type=Path, required=True)
            p.add_argument("--out", type=Path, required=True)
            p.set_defaults(handler=workflow.report)
        else:
            p.add_argument("--root", type=Path, default=release.BASE)
            p.add_argument("--encoder", type=Path, default=experiment.DEFAULT_ENCODER)
            if name != "preflight":
                p.add_argument(
                    "--split", choices=("dev", "heldout_test"), default="dev"
                )
                p.add_argument("--events", type=Path)
                p.add_argument(
                    "--exclude-protocol", type=Path, action="append", default=[]
                )
            p.set_defaults(handler=release.execute)
    try:
        # These tools use exactly the frozen study schema, packet signatures and audit checks.
        if argv and (
            argv[0].startswith("human-")
            or argv[0] in {"review-step", "limits", "queue", "recheck"}
        ):
            pin = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
            pin.add_argument("--lock-sha256", required=True)
            args, rest = pin.parse_known_args(argv)
            release.check(args.lock_sha256)
            from scripts.run_loan_v35 import main as shared

            return shared([*rest, "--lock-sha256", PROTOCOL["baseline_v35"]])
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
    ) as exc:
        print(common.encode({"status": "FAIL", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
