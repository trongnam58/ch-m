"""Offline runner. The default action only exercises invented events."""

import json
import sys
from argparse import ArgumentParser
from pathlib import Path

from . import release
from .samples import smoke


def main(argv=None):
    parser = ArgumentParser()
    parser.add_argument(
        "mode",
        choices=[
            "check",
            "test",
            "dev",
            "verify-dev",
            "heldout",
            "smoke",
            "package",
            "measure",
            "draft",
            "compile",
            "compare",
            "inspect",
            "assess",
        ],
        nargs="?",
        default="smoke",
    )
    parser.add_argument("--confirm-heldout", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--lock-sha256")
    parser.add_argument("--rule")
    for arg in ("output", "input", "reviews", "proposal"):
        parser.add_argument("--" + arg, type=Path)
    args = parser.parse_args(argv)
    mode = args.mode
    if args.confirm_heldout != (mode == "heldout"):
        parser.error("Supply --confirm-heldout only for an explicit heldout run")
    if mode == "heldout" and not args.lock_sha256:
        parser.error("An explicit lock is required")
    pin = args.lock_sha256 or release.PIN.read_text().strip()
    release.verify(pin)

    def load(path):
        if not path:
            parser.error("Required input file is missing")
        return json.loads(path.read_bytes())

    if mode == "test":
        import subprocess

        return subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "--tb=short", "v82/tests"],
            cwd=release.ROOT,
            check=False,
        ).returncode
    if mode == "check":
        result = release.check(pin)
    elif mode == "smoke":
        result = smoke()
    elif mode == "inspect":
        result = release.inspect(release.OUT / "dev", pin, "dev")
    elif mode == "package":
        result = release.package(args.output or release.OUT / "BPIC82-public.zip")
    elif mode in ("dev", "verify-dev", "heldout"):
        result = release.experiment(
            "heldout" if mode == "heldout" else "dev",
            pin,
            args.confirm_heldout,
            args.workers,
            mode == "verify-dev",
        )
    elif mode == "measure":
        from v52.release import load as dataset

        from .integration import compare_cost

        release.check(pin)
        result = compare_cost(dataset("dev", False)[0])
    elif mode in ("assess", "compare"):
        from .matched import compare

        data = load(args.input)
        if mode == "assess":
            from .integration import evaluate_case

            # External bank assertions are accepted only by the custodian Python API.
            result = evaluate_case(data)
        else:
            result = compare(data)
    else:
        from .specs import compile_replay, draft

        proposal = load(args.proposal) if args.proposal else None
        if mode == "draft":
            if not args.rule:
                parser.error("--rule is required")
            result = draft(args.rule, proposal=proposal)
        else:
            result = compile_replay(
                load(args.input), load(args.reviews), proposal=proposal
            )
    if args.output and mode != "package":
        release.save(args.output, result)
        print(args.output)
    else:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
