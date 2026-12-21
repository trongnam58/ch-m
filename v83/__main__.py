"""Offline BPIC 2017 runner. Synthetic smoke checks are the default."""

import json
import sys
from argparse import ArgumentParser
from pathlib import Path

from . import release


def smoke():
    from v82.samples import fixture, row

    from .integration import evaluate_case
    from .matched import compare

    case = evaluate_case(fixture())
    unknown = [
        row("o", "O_Create Offer", 1, CreditScore=65),
        row("x", "O_Accepted", 2, "o"),
        row("d", "O_Cancelled", 3, "o") | {"time:timestamp": None},
        row("p", "A_Pending", 4),
    ]
    pair = compare(unknown)
    if (
        len(case["rules"]) != 22
        or case["legal_verdict"] is not None
        or any(pair[k]["R17"]["state"] != "UNKNOWN" for k in ("kg", "sql"))
        or case["rules"]["R20"]["technical_certificate"]
    ):
        raise ValueError("Synthetic regression")
    return {
        "status": "PASS",
        "rules": 22,
        "R17_missing_terminal_time": "UNKNOWN",
        "heldout_read": False,
    }


def main(argv=None):
    p = ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "mode",
        nargs="?",
        default="smoke",
        choices=(
            "smoke",
            "check",
            "test",
            "dev",
            "verify-dev",
            "inspect",
            "package",
            "ready",
            "heldout",
            "assess",
            "suggest",
            "compare",
        ),
    )
    p.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    p.add_argument("--lock-sha256")
    p.add_argument("--dev-sha256")
    p.add_argument("--confirm-heldout", action="store_true")
    p.add_argument("--input", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--event-id")
    args = p.parse_args(argv)
    mode = args.mode
    if (mode == "heldout") != args.confirm_heldout:
        p.error("Only a heldout run requires --confirm-heldout")
    if mode in {"ready", "heldout"} and (not args.lock_sha256 or not args.dev_sha256):
        p.error("Both independently saved SHA-256 values are required")
    if mode not in {"assess", "compare", "suggest"} and (
        args.input or args.output or args.event_id
    ):
        p.error("Case arguments only apply to case modes")
    pin = args.lock_sha256 or release.PIN.read_text().strip()
    release.verify(pin)
    if mode == "smoke":
        result = smoke()
    elif mode == "check":
        result = release.check(pin)
    elif mode == "test":
        from .reproduction import tests

        tests(release.ROOT)
        result = {"status": "PASS"}
    elif mode == "package":
        from .reproduction import package

        result = package(pin)
    elif mode == "ready":
        result = release.ready(pin, args.dev_sha256)
    elif mode == "inspect":
        release.check(pin)
        result = release.inspect(release.OUT / "dev", pin, manifest_pin=args.dev_sha256)
    elif mode in ("dev", "verify-dev", "heldout"):
        result = release.experiment(
            "heldout" if mode == "heldout" else "dev",
            pin,
            confirmed=args.confirm_heldout,
            workers=args.workers,
            replay=mode == "verify-dev",
            dev_pin=args.dev_sha256,
        )
    else:
        if (
            not args.input
            or not args.output
            or (mode == "suggest") != bool(args.event_id)
        ):
            p.error("Provide --input and --output. Only suggest also needs --event-id")
        release.check(pin)
        rows = json.loads(args.input.read_bytes())
        if (
            not isinstance(rows, list)
            or not rows
            or not all(isinstance(row, dict) for row in rows)
        ):
            p.error("One application as a nonempty JSON array is required")
        if mode == "assess":
            result = release.integration.evaluate_case(rows)
        elif mode == "suggest":
            result = release.edges.suggest(rows, args.event_id)
        else:
            from .matched import compare

            result = compare(rows)
        release.write(args.output, result)
        result = {"status": "PASS", "output": str(args.output), "legal_verdict": None}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
