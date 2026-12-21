"""BPIC84 offline operator CLI. There is no held-out data selector."""

import argparse
import hashlib
import json
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path

from research.bpic83 import check as analysis
from v83 import release

from . import benchmark, io, study
from .service import Ledger, Session

BASE = "dff508ce5026ba263970d38e812fc83e45c9d980ffb9a352fc017494c328f160"


def verify():
    release.verify(BASE)
    if release.PIN.read_text().strip() != BASE:
        raise ValueError("Baseline pin mismatch")
    analysis.verify()


def fingerprint():
    base = Path(__file__).resolve().parent
    h = hashlib.sha256(BASE.encode())
    for filename in sorted(base.rglob("*.py")):
        h.update(filename.relative_to(base).as_posix().encode() + b"\0")
        h.update(filename.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def demo():
    f = next(benchmark.families())
    db = Ledger()
    try:
        strict = Session(f.worlds, f.viewer, db)
        permitted = Session(
            [replace(f.worlds[0], secret=None)],
            replace(f.viewer, mode="permitted", subject="P099"),
            db,
        )
        return {
            "strict": [strict.ask(*q) for q in f.queries],
            "status_authorized": [permitted.ask(*q) for q in f.queries],
        }
    finally:
        db.close()


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for name in (
        "check",
        "ready",
        "robustness",
        "demo",
        "dev",
        "benchmark",
        "example",
        "template",
        "prepare",
        "reconcile",
        "score",
        "request",
        "evaluate",
    ):
        p = commands.add_parser(name, allow_abbrev=False)
        if name == "ready":
            p.add_argument("--lock-sha256")
        if name in ("prepare", "reconcile", "score"):
            p.add_argument("--folder", type=Path, required=True)
        if name in ("request", "evaluate"):
            p.add_argument("--input", type=Path, required=True)
        if name == "request":
            p.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args(argv)
    verify()
    if args.cmd == "ready":
        from .freeze import ready

        return ready(args.lock_sha256)
    if args.cmd == "robustness":
        from .robustness import extended_benchmark, masks

        return {
            "source_sha256": fingerprint(),
            "extended": extended_benchmark(),
            "masks": masks(),
        }
    if args.cmd == "demo":
        return demo()
    if args.cmd == "check":
        check = demo()
        refs = benchmark.references()
        if (
            check["strict"] != [{"kind": "withheld"}]
            or check["status_authorized"][0]["kind"] != "status"
            or refs["kg"] != refs["n"]
            or refs["kg"] != refs["sql"]
        ):
            raise ValueError("Smoke test failed")
        return {
            "baseline": "8.3",
            "source_sha256": fingerprint(),
            "analysis": "verified",
            "synthetic": "pass",
            "scope": "development only",
            "independent_validation": "not assessed",
        }
    if args.cmd == "example":
        return io.example()
    if args.cmd == "template":
        return io.template()
    if args.cmd == "dev":
        return {"source_sha256": fingerprint(), **benchmark.development()}
    if args.cmd == "benchmark":
        return {
            "source_sha256": fingerprint(),
            "privacy": benchmark.stress(),
            "reference": benchmark.references(),
        }
    if args.cmd in ("prepare", "reconcile", "score"):
        return {args.cmd: getattr(study, args.cmd)(args.folder)}
    doc = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if args.cmd == "evaluate":
        receipt = args.input.parent / "receipt.json"
        if (
            receipt.is_file()
            and json.loads(receipt.read_bytes()).get("stage")
            == "single_reader_unadjudicated"
        ):
            raise ValueError("Use the adjudicated workflow for round 01")
        return {"source_sha256": fingerprint(), **io.evaluate(doc)}
    return io.run_request(doc, args.ledger)


if __name__ == "__main__":
    try:
        print(
            json.dumps(
                run(), ensure_ascii=True, sort_keys=True, indent=2, default=sorted
            )
        )
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        sqlite3.Error,
        OSError,
        OverflowError,
    ):
        # Operator error only. Never reflect a private row or request in stderr.
        print("BPIC84 input, destination or integrity check failed.", file=sys.stderr)
        sys.exit(2)
