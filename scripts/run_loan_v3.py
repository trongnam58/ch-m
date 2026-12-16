"""Offline BPIC2017 evidence checks. No LLM clients, no default reserved run."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import loan_benchmark as v2
from src.loan_v3 import adjudication, d4, experiment, human, queue, release
from src.loan_v3.common import BASE, encode, fresh


def workflow(args):
    from scripts.run_loan_compliance import main as pipeline

    with fresh(args.out) as dest:
        source = dest / "expert_run"
        pipeline(
            [
                "experiment",
                "--modes",
                "expert",
                "--events",
                str(args.events),
                "--out",
                str(source),
            ]
        )
        queue.run(
            argparse.Namespace(run=source, out=dest / "review", experiment_sha256=None)
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("prepare", "Generate D4 inputs only"),
        ("run", "Evaluate one prepared split once"),
        ("verify", "Validate a completed D4 run and recompute metrics"),
        (
            "preflight",
            "Reproduce dev and validate the release. Never inspect the test split.",
        ),
    ):
        p = subs.add_parser(name, help=description)
        p.add_argument("--root", type=Path, default=BASE)
        p.add_argument("--encoder", type=Path, default=experiment.DEFAULT_ENCODER)
        p.add_argument("--lock-sha256")
        if name != "preflight":
            p.add_argument("--split", choices=("dev", "heldout_test"), default="dev")
        if name in ("prepare", "run"):
            p.add_argument("--events", type=Path)
            p.add_argument(
                "--exclude-protocol",
                type=Path,
                action="append",
                default=[],
                help="Repeat for each independent application packet",
            )
    p = subs.add_parser(
        "workflow", help="Build local expert evidence and review queue from raw events"
    )
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(handler=workflow)
    queue.register(subs)
    adjudication.register(subs)
    human.register(subs)
    for sub in subs.choices.values():
        if sub.get_default("handler") is not None:
            sub.add_argument("--lock-sha256")
    args = parser.parse_args(argv)
    try:
        if hasattr(args, "handler"):
            release.check_release(args.lock_sha256)
            return args.handler(args) or 0
        root = args.root
        if args.command == "preflight":
            print(encode(release.preflight(root, args.encoder, args.lock_sha256)))
            return 0
        release.check_release(args.lock_sha256)
        if args.command == "verify":
            print(encode(release.verify_run(root, args.split, args.encoder)))
            return 0
        source = args.events or (d4.DEV_LOG if args.split == "dev" else v2.ARCHIVE_LOG)
        if args.split == "heldout_test":
            release.preflight(root, args.encoder, args.lock_sha256)
            if len(args.exclude_protocol) < 2:
                raise ValueError(
                    "Pass --exclude-protocol for both the pilot and the independent review protocol"
                )
        elif args.exclude_protocol:
            raise ValueError("Exclusions apply only to reserved preparation")
        if args.command == "prepare":
            print(
                encode(release.prepare(root, args.split, source, args.exclude_protocol))
            )
        else:
            if args.split == "heldout_test":
                release.confirm_reserved(root, source, args.exclude_protocol)
            elif args.events:
                raise ValueError("Specify the dev source only during prepare")
            print(encode(release.replay(root, args.split, args.encoder)))
        return 0
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        RuntimeError,
        ImportError,
    ) as error:
        print(
            encode({"status": "FAIL", "command": args.command, "error": str(error)}),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
