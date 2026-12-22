"""python -m v88 dev|rehearse|heldout|report|verify. Offline; no network and no keys.

dev       cross-fitted evaluation on the 125 dev cases.
rehearse  the D4 code path on dev, wrapped around the v8.4.1 dev replay. No D4 read.
heldout   owner only, once: the v8.4.1 owner run opens D4; v8.8 scores the same cohort.
report    re-render REPORT.md, figure and queue from an existing metrics.json.
verify    check files against the manifest and the current code; print the code digest.
"""

import argparse
import sys
from pathlib import Path

from . import output

DEFAULT = {
    "dev": output.RESULTS / "dev",
    "rehearse": output.RESULTS / "rehearsal",
    "heldout": output.RESULTS / "heldout",
    "report": output.RESULTS / "dev",
    "verify": output.RESULTS / "dev",
}


def _pct(x):
    return "n/a" if x is None else f"{x:.2%}"


def _line(m):
    r = m["methods"]["common"]["v88"]
    passed = sum(c["passed"] for c in m["preregistered"]["checks"])
    return (
        f"v8.8 {m['audit']['mode']}: common coverage {_pct(r['coverage'])}, "
        f"risk {_pct(r['risk'])}; hypotheses {passed}/{len(m['preregistered']['checks'])} met."
    )


def _own_folder(ap, mode, out):
    """Each kind of result lives in its own folder so preflight can trust it."""
    for other, folder in DEFAULT.items():
        if other not in (mode, "report", "verify") and out.resolve() == folder.resolve():
            ap.error(f"{out} is reserved for {other} results")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m v88", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=tuple(DEFAULT))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--lock-sha256", help="v8.4.1 study lock, saved independently")
    ap.add_argument("--code-sha256", help="v8.8 code digest of the dev and rehearsal results")
    ap.add_argument("--confirm-heldout", action="store_true")
    args = ap.parse_args(argv)
    out = args.out or DEFAULT[args.mode]
    if args.confirm_heldout != (args.mode == "heldout"):
        ap.error("Only the owner run confirms the reserved split")
    if args.mode == "dev":
        from .evaluate import run

        _own_folder(ap, "dev", out)
        code = output.code_digest()
        m = output.save(run(workers=args.workers), out, code)
        print(_line(m) + f" Report: {out / 'REPORT.md'}")
        return 0
    if args.mode == "rehearse":
        from .heldout import rehearse

        _own_folder(ap, "rehearse", out)
        m = rehearse(out, args.workers)
        print(_line(m) + f" Rehearsal only, not for reporting: {out / 'REPORT.md'}")
        return 0
    if args.mode == "heldout":
        from .heldout import HELDOUT, owner

        if not args.lock_sha256 or not args.code_sha256:
            ap.error("Supply --lock-sha256 and --code-sha256 saved before the run")
        if out != HELDOUT:
            ap.error("D4 results have one fixed location")
        m = owner(args.lock_sha256, args.code_sha256, confirmed=True, workers=args.workers)
        print(_line(m) + f" Report: {out / 'REPORT.md'}")
        return 0
    if args.mode == "report":
        output.render(output.read_json(out / "metrics.json"), out)
        return 0
    issues = output.problems(out)
    print("\n".join(issues) if issues else f"OK {out}")
    print("v8.8 code digest: " + output.code_digest())
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
