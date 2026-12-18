"""Offline entry point. The official experiment remains isolated in its own release."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from . import VERSION
from .evidence import Register, parse_json
from .graph import (
    CASE,
    CHANNELS,
    DEV,
    DEV_SHA,
    RESERVED,
    ROOT,
    Graph,
    encode,
    sha,
    text,
)
from .neural import rank
from .pipeline import DirectLookup, run


def read_log(path, digest):
    if digest == RESERVED:
        raise ValueError("Reserved input is outside v5")
    raw = path.read_bytes()
    if sha(raw) != digest:
        raise ValueError("Unexpected input hash")
    frame = pd.read_parquet(BytesIO(raw))
    if (
        frame.empty
        or CASE not in frame
        or not frame.columns.is_unique
        or frame[CASE].isna().any()
    ):
        raise ValueError("Missing or invalid applications")
    return [
        Graph.build(rows.to_dict("records"), digest)
        for _, rows in frame.groupby(CASE, observed=True)
    ]


@contextmanager
def publish(target, verify=False):
    if verify:
        if not target.is_dir():
            raise ValueError("Missing run directory")
        with TemporaryDirectory() as temp:
            work = Path(temp)
            yield work

            def hashes(root):
                return {
                    p.relative_to(root): sha(p.read_bytes())
                    for p in root.rglob("*")
                    if p.is_file()
                }

            if hashes(work) != hashes(target):
                raise ValueError("Replay does not match saved results")
        return
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        work = Path(temp) / "run"
        work.mkdir()
        yield work
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        work.rename(target)


def write(path, data):
    path.write_bytes((encode(data) + "\n").encode())


def export(dest, records, simulation=False):
    from .graph import clause_index

    counts = Counter()
    for result in records:
        for item in result["rules"].values():
            for scope in ("status", "observed", "supported"):
                counts[scope + "_" + item[scope]] += 1
    report = {
        "version": VERSION,
        "cases": len(records),
        "counts": dict(counts),
        "simulation": simulation,
        "changes": sum(len(r["history"]) for r in records),
        "conflicts": sum(len(r["conflicts"]) for r in records),
        "pending_reviews": sum(bool(r["pending_review"]) for r in records),
        "source": records[0]["source"],
        "channel": records[0]["channel"],
        "model": records[0]["model"],
        "retrieval": records[0]["retrieval"],
        "register": records[0]["register"],
        "legal_verdict": None,
    }
    write(dest / "summary.json", report)
    with (dest / "records.jsonl").open("wb") as f:
        for r in records:
            f.write((encode(r) + "\n").encode())
    template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    payload = encode(
        {"summary": report, "records": records, "clauses": clause_index()}
    ).replace("<", "\\u003c")
    (dest / "review.html").write_bytes(
        template.replace("__PAYLOAD__", payload).encode()
    )
    write(
        dest / "manifest.json",
        {p.name: sha(p.read_bytes()) for p in sorted(dest.iterdir())},
    )
    return report


def screen(args, dest):
    graphs = read_log(args.log, args.sha256)
    if bool(args.register) != bool(args.register_sha256):
        raise ValueError("Supply a register and its independent SHA-256")
    reg = Register.load(args.register, args.register_sha256) if args.register else None
    replies = defaultdict(list)
    cases = {g.case for g in graphs}
    if reg and any(cid not in cases for cid, _, _ in reg.facts):
        raise ValueError("Foreign case in register")
    for path in args.feedback:
        batch = parse_json(path.read_bytes())
        if not isinstance(batch, list) or not batch:
            raise ValueError("Expected nonempty submission list")
        for reply in batch:
            if not isinstance(reply, dict) or text(reply.get("case")) not in cases:
                raise ValueError("Foreign case in feedback")
            replies[reply["case"]].append(reply)
    if not set(replies) <= cases:
        raise ValueError("Noncanonical case in feedback")
    strategy = DirectLookup(reg) if args.lookup else None if args.no_neural else rank
    records = [
        run(
            g,
            channel=args.channel,
            rank=strategy,
            register=reg,
            feedback=replies[g.case],
        )
        for g in graphs
    ]
    return export(dest, records)


def main(argv=None):
    from .release import check

    cli = argparse.ArgumentParser(prog="python -m v5")
    commands = cli.add_subparsers(dest="cmd", required=True)
    gate = commands.add_parser("check")
    gate.add_argument("--lock-sha256", required=True)
    gate.add_argument("--references", action="store_true")
    for name in ("dev", "screen", "demo", "compare", "stress"):
        p = commands.add_parser(name)
        p.add_argument("--lock-sha256", help="Defaults to the local V5.1.sha256 pin")
        p.add_argument(
            "--verify", action="store_true", help="Replay and compare all saved files"
        )
        p.add_argument(
            "--output", type=Path, default=ROOT / "results/loan/workflow_v51" / name
        )
        if name == "screen":
            p.add_argument("--log", type=Path, required=True)
            p.add_argument("--sha256", required=True)
        if name in ("dev", "screen"):
            p.set_defaults(log=DEV, sha256=DEV_SHA)
            p.add_argument("--channel", choices=CHANNELS, default=CHANNELS[0])
            mode = p.add_mutually_exclusive_group()
            mode.add_argument("--no-neural", action="store_true")
            mode.add_argument(
                "--lookup",
                action="store_true",
                help="Exact registry lookup with symbolic checks",
            )
            p.add_argument("--register", type=Path)
            p.add_argument("--register-sha256")
            p.add_argument("--feedback", type=Path, action="append", default=[])
    args = cli.parse_args(argv)
    pin = args.lock_sha256
    if pin is None:
        pin = (ROOT / "V5.1.sha256").read_text(encoding="ascii").strip()
    check(pin)
    if args.cmd == "check":
        report = {"version": VERSION, "lock": pin}
        if args.references:
            from .experiments.references import references

            report.update(references())
        print(encode(report))
        return
    with publish(args.output, args.verify) as dest:
        if args.cmd == "stress":
            from .experiments.stress import stress

            report = stress()
            write(dest / "stress.json", report)
        elif args.cmd == "compare":
            from .experiments.compare import compare

            report = compare(read_log(DEV, DEV_SHA))
            write(dest / "comparison.json", report)
        elif args.cmd == "demo":
            from .experiments.demo import demo

            report = demo(dest)
        else:
            report = screen(args, dest)
    if args.cmd == "compare":
        report = {k: v for k, v in report.items() if k != "ranking"}
    print(
        encode({"output": str(args.output), "verified": args.verify, "summary": report})
    )


if __name__ == "__main__":
    main()
