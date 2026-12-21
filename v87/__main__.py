"""Offline development and aggregate diagnostics. No reserved split selector."""

import argparse
import json
import time
from pathlib import Path

from research.bpic86_limits import probe, robust, twins
from v52.publication import publish
from v83 import release
from v85 import baseline
from v86 import __main__ as prior

from . import report, stress, study, synthetic, workflow

ROOT = Path(__file__).resolve().parent
OUT = baseline.OUT.parent / "workflow_v87"
BASE = "d7acc00914de2ccfe158a0a22d2b7f94384f9bad678d1aeb8757e38b850eb2ac"
FILES = ("metrics.json", "REPORT.md")


def inputs_stamp(data):
    frozen = prior.identity(data)
    if (
        OUT.resolve() != OUT
        or not OUT.is_relative_to(release.ROOT)
        or frozen["source"] != BASE
    ):
        raise ValueError("Unexpected output or v8.6 source")
    folder86 = prior.folder(frozen)
    _, models = prior.verify(folder86, frozen)
    files = [
        *sorted(ROOT.glob("*.py")),
        ROOT.parent / "Run-Study87.ps1",
        *(Path(m.__file__) for m in (probe, robust, twins)),
    ]
    return {
        "source": baseline.source(files),
        "baseline_v86": BASE,
        "manifest_v86": release.digest(folder86 / "manifest.json"),
        "dev_manifest": data["manifest"],
        "split": "dev",
        "heldout_read": False,
        "new_api_calls": 0,
    }, models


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

    if (
        set(metrics) != {"study", "synthetic", "replay"}
        or report.render(metrics).encode() != (path / "REPORT.md").read_bytes()
        or metrics["synthetic"] != synthetic.benchmark()
        or metrics["replay"]["groups"]["clean"]["base"]
        != metrics["study"]["profiles"]["raw"]["binary"]
    ):
        raise ValueError("Inconsistent development report")
    return metrics


def develop(logs, data, stamp):
    target = folder(stamp)
    metrics = {
        "synthetic": synthetic.benchmark(),
        "study": study.measure(logs, data),
        "replay": stress.measure(logs, data),
    }
    if stamp != inputs_stamp(data)[0]:
        raise ValueError("Study inputs changed")
    if not target.exists():
        with publish(target) as tmp:
            release.write(tmp / "metrics.json", metrics)
            (tmp / "REPORT.md").write_bytes(report.render(metrics).encode())
            release.write(
                tmp / "manifest.json",
                {**stamp, "files": {k: release.digest(tmp / k) for k in FILES}},
            )
            verify(tmp, stamp)
    if baseline.digest(verify(target, stamp)) != baseline.digest(metrics):
        raise ValueError("Existing result differs from replay")


def review(logs, models, args):
    document = json.loads(args.grant.read_text(encoding="utf-8-sig"))
    if isinstance(document, dict) and "assignments" in document:
        if (
            set(document)
            - {"assignments", "opening", "prices", "subscriptions", "source_budget"}
            or type(document["assignments"]) is not list
            or any(
                type(document.get(k, {})) is not dict
                for k in ("prices", "subscriptions")
            )
        ):
            raise ValueError("Invalid operator envelope")
        grants = [prior.parse_grant(a) for a in document.pop("assignments")]
        options = document
    else:
        grants = [prior.parse_grant(document)]
        options = {}
    return workflow.batch(
        logs,
        grants,
        budget=args.budget,
        goal=args.goal or "cases",
        now=int(time.time()),
        models=models,
        **options,
    )


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "mode",
        nargs="?",
        choices=("check", "dev", "verify", "review", "synthetic"),
        default="check",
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

    if args.mode == "synthetic":
        return {"status": "PASS", "synthetic": synthetic.benchmark()}
    logs, data = baseline.inputs()
    stamp, models = inputs_stamp(data)
    target = folder(stamp)
    if args.mode == "dev":
        develop(logs, data, stamp)
    status = {
        "status": "PASS",
        "dev_cases": len(logs),
        "baseline_v86": BASE,
        "heldout_read": False,
        "new_api_calls": 0,
        "current_report": target.exists(),
    }
    if args.mode == "check" and not target.exists():
        return status
    metrics = verify(target, stamp)
    if args.mode == "review":
        return review(logs, models, args)
    return {
        **status,
        "report": str(target / "REPORT.md"),
        "metrics_sha256": baseline.digest(metrics),
        "observed": metrics["study"]["observed"],
        "raw": metrics["study"]["profiles"]["raw"],
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
