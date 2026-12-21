"""Offline BPIC 2017 study. The default verifies development artifacts only."""

import argparse
import json

from . import study


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "mode",
        nargs="?",
        default="ready",
        choices=("ready", "dev", "heldout", "report"),
    )
    parser.add_argument("--lock-sha256")
    parser.add_argument("--confirm-heldout", action="store_true")
    args = parser.parse_args(argv)
    if args.confirm_heldout != (args.mode == "heldout"):
        parser.error("Only an explicit owner run may confirm the reserved split")
    if args.mode == "heldout":
        if not args.lock_sha256:
            parser.error("Supply the independently saved study lock")
        return study.owner(args.lock_sha256, confirmed=args.confirm_heldout)
    if args.mode == "dev":
        if args.lock_sha256 is not None:
            study.lock(args.lock_sha256)
        return study.dev()
    if args.mode == "report":
        return study.report(args.lock_sha256)
    return study.ready(args.lock_sha256)


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
