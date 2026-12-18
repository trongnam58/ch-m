"""The default action only checks local dependencies."""

import argparse

from v5.graph import ROOT, encode

from . import experiment, release, study


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m v52")
    cli.add_argument(
        "mode",
        choices=(
            "check",
            "smoke",
            "dev",
            "heldout",
            "study",
            "adjudicate",
            "seal",
            "score",
        ),
        nargs="?",
        default="check",
    )
    cli.add_argument("--confirm-heldout", action="store_true")
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    cli.add_argument("--lock-sha256")
    cli.add_argument("--gold-sha256")
    args = cli.parse_args(argv)
    mode = args.mode
    if args.confirm_heldout != (mode == "heldout"):
        raise ValueError(
            "Only the reserved mode accepts and requires --confirm-heldout"
        )
    if args.verify and mode not in ("dev", "smoke", "heldout"):
        raise ValueError("Use --verify only with an experiment")
    if (args.gold_sha256 is not None) != (mode == "score"):
        raise ValueError("Only score accepts and requires --gold-sha256")
    pin = (
        args.lock_sha256
        if args.lock_sha256 is not None
        else (ROOT / "V5.2.sha256").read_text(encoding="ascii").strip()
    )
    release.check(pin)
    if mode == "check":
        return {
            "status": "PASS",
            "lock": pin,
            "official_file_present": release.v38.OFFICIAL.is_file(),
            "heldout_read": False,
        }
    if mode in ("dev", "smoke", "heldout"):
        return experiment.run(
            mode, pin, args.workers, args.confirm_heldout, args.verify
        )
    root = study.HOME
    if mode == "study" and not root.exists():
        d = study.prepare(root, pin)
    else:
        d = study.verify(root, pin)
    if mode == "study":
        return {
            "study": study.ID,
            "path": str(root),
            "tasks": len(d["predictions"]),
            "forms": 6,
        }
    if mode == "adjudicate":
        return study.adjudicate(root, d)
    if mode == "seal":
        return study.seal(root, d)
    result = study.score(root, d, args.gold_sha256)
    return {k: v for k, v in result.items() if k != "paired"}


if __name__ == "__main__":
    print(encode(main()))
