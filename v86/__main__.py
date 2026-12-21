"""Development only, no credentials, no reserved-split or network switch."""

import argparse
import json
import time
from pathlib import Path

from research.bpic85_review import diagnostics, replay, study
from v5.graph import key
from v52.publication import publish
from v83 import release
from v84 import io
from v85 import baseline
from v85.__main__ import source as baseline_source

from . import acquisition, benchmark, report, workflow

ROOT = Path(__file__).resolve().parent
OUT = baseline.OUT.parent / "workflow_v86"
BASE = "1c81db1b77f6407ab027f0ec9120a842472bf3aa760644a1095fb58e45ce8587"
FILES = ("metrics.json", "REPORT.md", "models.json")


def identity(data):
    if (
        OUT.resolve() != OUT
        or not OUT.is_relative_to(release.ROOT)
        or baseline_source() != BASE
    ):
        raise ValueError("Unexpected output location or changed v8.5 baseline")
    files = [
        *sorted(ROOT.glob("*.py")),
        ROOT.parent / "Run-Study86.ps1",
        *(Path(m.__file__) for m in (replay, study, diagnostics)),
    ]
    return {
        "baseline_v85": BASE,
        "source": baseline.source(files),
        "split": "dev",
        "heldout_read": False,
        "new_api_calls": 0,
        "dev_manifest": data["manifest"],
    }


def folder(stamp):
    return OUT / ("dev-" + baseline.digest(stamp)[:16])


def verify(path, stamp):
    if (
        path.resolve() != path
        or {p.name for p in path.iterdir()} != set(FILES) | {"manifest.json"}
        or any(p.is_symlink() or not p.is_file() for p in path.iterdir())
    ):
        raise ValueError("Unexpected run files")
    digests = {k: release.digest(path / k) for k in FILES}
    if json.loads((path / "manifest.json").read_bytes()) != {**stamp, "files": digests}:
        raise ValueError("Invalid dev receipt")
    metrics = json.loads((path / "metrics.json").read_bytes())
    models = json.loads((path / "models.json").read_bytes())
    paired = {
        "case_views": metrics["case_views"],
        "results": metrics["replay"],
        "models": models,
    }
    if (
        len(models) != replay.FOLDS
        or report.render(metrics).encode() != (path / "REPORT.md").read_bytes()
        or baseline.digest(paired) != metrics["paired_sha256"]
    ):
        raise ValueError("Inconsistent dev replay")
    return metrics, models


def develop(logs, data, stamp, *, run):
    target = folder(stamp)
    if run:
        measured = benchmark.measure(logs, data)
        models = measured["models"]
        metrics = {
            "operator": report.operator_metrics(logs, models),
            "case_views": measured["case_views"],
            "replay": measured["results"],
            "paired_sha256": baseline.digest(measured),
        }
        if stamp != identity(data):
            raise ValueError("Inputs changed during study")
        if not target.exists():
            with publish(target) as tmp:
                release.write(tmp / "metrics.json", metrics)
                release.write(tmp / "models.json", models)
                (tmp / "REPORT.md").write_bytes(report.render(metrics).encode())
                release.write(
                    tmp / "manifest.json",
                    {**stamp, "files": {k: release.digest(tmp / k) for k in FILES}},
                )
                verify(tmp, stamp)
        if baseline.digest(verify(target, stamp)) != baseline.digest((metrics, models)):
            raise ValueError("Existing result differs from replay")
    actual, _ = verify(target, stamp)
    return {
        "status": "PASS",
        "report": str(target / "REPORT.md"),
        "counts": actual["operator"]["counts"],
        "paired_sha256": actual["paired_sha256"],
        "heldout_read": False,
        "new_api_calls": 0,
    }


def parse_grant(document):
    """Operator-provisioned envelope only. These fields do not authenticate anyone."""
    if (
        not isinstance(document, dict)
        or "audience" not in document
        or set(document) - {"audience", "derived", "sources"}
    ):
        raise ValueError("Invalid authority envelope")
    audience, _, _ = io.parse(
        {
            "audience": document["audience"],
            "worlds": [{"rows": []}],
            "queries": [["R01", "status"]],
        }
    )
    sources = document.get("sources", [])
    if type(sources) is not list or any(type(s) is not str for s in sources):
        raise ValueError("Invalid source grant")
    return workflow.Access(audience, document.get("derived", False), frozenset(sources))


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "mode", nargs="?", choices=("check", "dev", "verify", "review"), default="check"
    )
    parser.add_argument("--grant", type=Path)
    parser.add_argument("--budget", type=int)
    parser.add_argument("--goal", choices=("flags", "cases"))
    args = parser.parse_args(argv)
    if args.mode == "review":
        if not args.grant or args.budget is None or args.budget < 0:
            parser.error(
                "Review needs a trusted local grant and a nonnegative review budget"
            )
    elif args.grant is not None or args.budget is not None or args.goal is not None:
        parser.error("Only review accepts operator options")
    logs, data = baseline.inputs()
    stamp = identity(data)
    target = folder(stamp)
    if args.mode == "check":
        if target.exists():
            verify(target, stamp)
        return {
            "status": "PASS",
            "dev_cases": len(logs),
            "baseline_v85": BASE,
            "current_report": target.exists(),
            "heldout_read": False,
            "new_api_calls": 0,
        }
    if args.mode == "review":
        document = json.loads(args.grant.read_text(encoding="utf-8-sig"))
        _, models = verify(target, stamp)
        if isinstance(document, dict) and "assignments" in document:
            if (
                set(document) - {"assignments", "opening", "prices"}
                or type(document["assignments"]) is not list
                or type(document.get("prices", {})) is not dict
            ):
                raise ValueError("Invalid batch envelope")
            return workflow.batch(
                logs,
                [parse_grant(a) for a in document["assignments"]],
                now=int(time.time()),
                budget=args.budget,
                goal=args.goal or "cases",
                opening=document.get("opening", 0),
                prices=document.get("prices", {}),
            )
        access = parse_grant(document)
        cid = access.audience.grant.case
        if cid not in logs:
            return {"kind": "withheld"}
        return workflow.present(
            logs[cid],
            access,
            now=int(time.time()),
            budget=args.budget,
            goal=args.goal or "cases",
            model=models[acquisition.partitions(logs)[key(cid)]],
            acquisition_budget=1,
        )
    return develop(logs, data, stamp, run=args.mode == "dev")


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
