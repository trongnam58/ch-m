"""python -m sealed check|rehearse|owner

check     every gate that does not need D4; prints the seal of the pinned code
rehearse  the whole v9.0 and readings part on 512 external cases, not for reporting. No D4.
owner     owner only: opens D4. Needs --confirm-d4 and the seal printed by `rehearse`.
"""

import argparse
import sys

from . import run


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m sealed",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    ap.add_argument("mode", choices=("check", "rehearse", "owner"))
    ap.add_argument("--workers", type=int, default=2, choices=range(1, 9))
    ap.add_argument("--seal", help="printed by rehearse, saved before the run")
    ap.add_argument("--confirm-d4", action="store_true")
    args = ap.parse_args(argv)
    if args.confirm_d4 != (args.mode == "owner") or bool(args.seal) != (args.mode == "owner"):
        ap.error("Only owner takes --confirm-d4 and --seal, and it needs both")
    if args.mode == "owner":
        run.owner(args.seal, args.workers)
        return 0
    if args.mode == "rehearse":
        print(f"Diễn tập xong, chưa đọc D4. Dấu mã: {run.rehearse(args.workers)}")
        return 0
    if (run.OUT / "attempt.json").exists():
        print("D4 đã mở. Lượt chạy bị ngắt thì xem README.")
        return 1
    now = run.pins()
    issues = run.rehearsed(now)
    run.old_gates()
    print("\n".join(issues) or f"Sẵn sàng, chưa đọc D4. Dấu mã: {run.seal(now)}")
    print(f"RAM trống: {run.free_gb():.1f} GB")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
