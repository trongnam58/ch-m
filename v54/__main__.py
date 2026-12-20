"""One entry point for verification, routing and isolated dev studies."""

import argparse
import json
import re
from pathlib import Path

from . import release

SPLITS = ("smoke", "dev", "heldout")
MODES = (*SPLITS, "check", "study", "adjudicate", "seal", "score", "feedback")


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--confirm-heldout", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--gold-sha256")
    parser.add_argument("--register", type=Path)
    parser.add_argument("--register-sha256")
    parser.add_argument("--reply", type=Path)
    parser.add_argument("--output")
    a = parser.parse_args(argv)
    if a.confirm_heldout != (a.mode == "heldout") or (
        a.verify and a.mode not in SPLITS
    ):
        parser.error("Invalid experiment flags")
    if (a.gold_sha256 is not None) != (a.mode == "score"):
        parser.error("--gold-sha256 is required for score only")
    for field in (a.register, a.register_sha256, a.reply, a.output):
        if (field is not None) != (a.mode == "feedback"):
            parser.error(
                "feedback alone requires register, register-sha256, reply and output together"
            )
    pin = a.lock_sha256
    if a.mode in SPLITS:
        return release.run(a.mode, pin, a.workers, a.confirm_heldout, a.verify)
    status = release.check(pin)
    if a.mode == "check":
        return status
    dev = release.BASE / "dev"
    release.inspect(dev, "dev", pin)
    if a.mode == "feedback":
        from . import feedback

        folder = release.BASE / "feedback"
        if (
            not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,55}", a.output)
            or re.fullmatch(
                "CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", a.output, re.IGNORECASE
            )
            or folder.is_symlink()
            or folder.resolve().parent != release.BASE.resolve()
            or (folder / a.output).is_symlink()
            or (folder / a.output).resolve().parent != folder.resolve()
        ):
            parser.error("Output must be a fresh simple directory name under feedback")
        return feedback.run(
            dev, folder / a.output, a.register, a.register_sha256, a.reply, pin
        )
    from . import study

    return study.run(a.mode, release.STUDY, dev, pin, a.gold_sha256)


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
