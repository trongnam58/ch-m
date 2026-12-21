"""Read-only rehearsal of a private plan or aggregate export after scoring."""

import argparse
import json
from pathlib import Path

from v83 import release, study

from .inputs import SOURCE, read
from .tables import csv_file


def confirm_plan(grant, logs, source):
    if type(grant.get("approved")) is not bool:
        raise ValueError("Approval must be an explicit boolean")
    expected = study.proposal(
        logs, source, grant["testers"], grant["readers"], grant["judge"], pin=SOURCE
    )
    if study._json(grant) != study._json(expected | {"approved": grant["approved"]}):
        raise ValueError("Plan differs from the pinned views")
    return {
        "status": "MATCH",
        "approved": grant["approved"],
        "tasks": len(expected["tasks"]),
        "testers": len(expected["testers"]),
        "readers": len(expected["readers"]),
    }


def aggregate(result):
    for stratum in study.STRATA:
        group = result["strata"][stratum]
        for scale in ("equal_task", "equal_person"):
            for name in ("exact", "ms", "exact_per_hour"):
                a, b = (group[arm][scale][name] for arm in study.ARMS)
                delta = group["delta_" + scale][name]
                if (
                    any(type(x) not in (int, float) for x in (a, b, delta))
                    or b - a != delta
                ):
                    raise ValueError("Inconsistent aggregate")
                yield {
                    "stratum": stratum,
                    "weighting": scale,
                    "metric": name,
                    "log": a,
                    "assisted": b,
                    "assisted_minus_log": delta,
                    "primary": stratum == "dev"
                    and scale == "equal_task"
                    and name == "exact",
                }
        for name in ("false_satisfaction_rate", "false_closure_rate"):
            a, b = (group[arm]["raw"][name] for arm in study.ARMS)
            if any(
                x is not None and (type(x) not in (int, float) or not 0 <= x <= 1)
                for x in (a, b)
            ):
                raise ValueError("Invalid rate")
            yield {
                "stratum": stratum,
                "weighting": "raw",
                "metric": name,
                "log": a,
                "assisted": b,
                "assisted_minus_log": None if a is None or b is None else b - a,
                "primary": False,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "report"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    release.verify(SOURCE)
    if args.action == "check":
        from v52.release import load

        logs, sample = load("dev", False)
        print(json.dumps(confirm_plan(read(args.path), logs, sample["source"])))
    else:
        path = args.path / "report"
        result = read(path / "summary.json")
        rows = list(aggregate(result))
        output = path / "aggregate.csv"
        csv_file(output, rows)
        print(output)
        print(
            json.dumps(
                {
                    k: result[k]
                    for k in (
                        "disputes",
                        "all_timeout_testers",
                        "duplicate_non_timeout_patterns",
                    )
                }
            )
        )


if __name__ == "__main__":
    main()
