"""CLI for the development-only comparison and local audit worklist."""

import argparse
import json
import time
from pathlib import Path

from v5.graph import key
from v52.publication import publish
from v83 import release
from v84 import io

from . import api, baseline, controls, metrics, patterns, review
from .report import render

ROOT = Path(__file__).resolve().parent


def source():
    return baseline.source(
        [
            *sorted(ROOT.glob("*.py")),
            ROOT.parent / "Run-Study85.ps1",
            ROOT.parent / "BPIC85.md",
        ]
    )


def models():
    replies = api.read_cache(api.location())
    if len(replies) != len(patterns.patterns()):
        raise ValueError(
            "Incomplete public cache. Use offline mode or explicitly populate the missing templates."
        )
    return replies


def audit(root, identity):
    if root.resolve() != root or {p.name for p in root.iterdir()} != {
        "metrics.json",
        "REPORT.md",
        "manifest.json",
    }:
        raise ValueError("Inconsistent study directory")
    if any(p.is_symlink() or not p.is_file() for p in root.iterdir()):
        raise ValueError("Invalid study file")
    stamp = json.loads((root / "manifest.json").read_bytes())
    actual = {p: release.digest(root / p) for p in ("metrics.json", "REPORT.md")}
    if stamp != {**identity, "files": actual}:
        raise ValueError("Development receipt changed")
    data = json.loads((root / "metrics.json").read_bytes())
    if render(data).encode() != (root / "REPORT.md").read_bytes():
        raise ValueError("Development report changed")
    return actual


def develop(*, cached=False, verify_only=False):
    logs, data = baseline.inputs()
    replies = models() if cached else {}
    comparison = (
        controls.read() if verify_only or controls.target().exists() else controls.run()
    )
    stamp = {
        "baseline": baseline.PIN,
        "source": source(),
        "controls": baseline.digest(comparison),
        "model_receipt": api.usage(replies)["receipt"] if cached else None,
        "split": "dev",
        "heldout_read": False,
    }
    folder = baseline.OUT / ("dev-" + baseline.digest(stamp)[:16])
    if not verify_only:
        results = metrics.execute(logs, data, replies)
        results.update(
            controls=comparison,
            split="dev",
            heldout_read=False,
            dev_manifest=data["manifest"],
            source=stamp["source"],
        )
        if stamp["source"] != source():
            raise ValueError("Source changed during development")
        if folder.exists():
            if json.loads((folder / "metrics.json").read_bytes()) != results:
                raise ValueError("Development replay mismatch")
        else:
            with publish(folder) as work:
                release.write(work / "metrics.json", results)
                persisted = json.loads((work / "metrics.json").read_bytes())
                (work / "REPORT.md").write_bytes(render(persisted).encode())
                files = {
                    p: release.digest(work / p) for p in ("metrics.json", "REPORT.md")
                }
                release.write(work / "manifest.json", {**stamp, "files": files})
                audit(work, stamp)
    return {
        "status": "PASS",
        "report": str(folder / "REPORT.md"),
        "heldout_read": False,
        "new_api_calls": 0,
        "files": audit(folder, stamp),
    }


def worklist(document, replies):
    # A provisioned local operator envelope from a trusted authority. It must
    # not be constructed by a recipient, a chat interface or a remote model.
    if set(document) != {"audience"}:
        raise ValueError("Expected a trusted audience envelope")
    viewer, _, _ = io.parse(
        {
            "audience": document["audience"],
            "worlds": [{"rows": []}],
            "queries": [["R01", "status"]],
        }
    )
    logs, _ = baseline.inputs()
    cid = viewer.grant.case
    if cid not in logs:
        return {"kind": "withheld"}
    op = next(
        x
        for x in release.integration._json_lines(release.OUT / "dev/operator.jsonl")
        if x["case_key"] == key(cid)
    )
    cards = review.cards(logs[cid], op, viewer, now=int(time.time()), proposals=replies)
    return {"kind": "worklist", "cards": cards} if cards else {"kind": "withheld"}


def run(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "mode",
        nargs="?",
        default="check",
        choices=("check", "controls", "offline", "dev", "verify", "prepare", "review"),
    )
    p.add_argument("--confirm-api", action="store_true")
    p.add_argument("--max-calls", type=int, default=0)
    p.add_argument("--grant", type=Path)
    args = p.parse_args(argv)
    if (args.grant is not None) != (args.mode == "review"):
        p.error("Only review accepts a grant")
    if args.mode == "prepare":
        if not args.confirm_api or not 1 <= args.max_calls <= api.LIMIT:
            p.error("Explicit API opt-in and a positive call limit are required")
        baseline.study.lock(baseline.PIN)
        baseline.study.base()
        return api.populate(confirmed=True, limit=args.max_calls)
    if args.confirm_api or args.max_calls:
        p.error("Unexpected network option")
    if args.mode == "check":
        logs, _ = baseline.inputs()
        return {
            "dev_cases": len(logs),
            "heldout_read": False,
            "new_api_calls": 0,
            "controls_available": controls.target().exists(),
            "cache": api.usage(api.read_cache(api.location())),
        }
    if args.mode == "controls":
        controls.run()
        return {"status": "PASS", "path": str(controls.target()), "heldout_read": False}
    if args.mode == "review":
        return worklist(
            json.loads(args.grant.read_text(encoding="utf-8-sig")), models()
        )
    return develop(cached=args.mode != "offline", verify_only=args.mode == "verify")


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
