"""Paired comparison in the same order on exactly the same local cohort."""
import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic

from v5.graph import ROOT, key, sha
from v55.policy import assess as frozen
from .data import logs, select, require


def baseline(rows):
    result = frozen(rows)
    return result["decisions"]


def commit(decisions):
    return key(sorted(decisions.items()))


def source():
    return {p.name: sha(p.read_bytes().replace(b"\r\n", b"\n"))
            for p in Path(__file__).parent.glob("*.py")}


def write(path, data):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["baseline", "compare"])
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--public", required=True, type=Path)
    p.add_argument("--split", required=True, choices=["dev", "external"])
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=5, choices=range(1, 9))
    p.add_argument("--out", type=Path, default=ROOT / "results/loan/workflow_v60")
    args = p.parse_args()
    dest = args.out / args.split
    dest.mkdir(exist_ok=True, parents=True)
    target = dest / (args.mode + ".json")
    require(not target.exists(), "Use a fresh output directory")
    start = monotonic()
    frame, cohort = select(args.data, args.public, args.split, args.limit)
    print(cohort, flush=True)
    task = baseline
    if args.mode == "compare":
        from .experiment import evaluate, finish
        task = evaluate
        prior = json.loads((dest / "baseline.json").read_bytes())
        require(prior["cohort"] == cohort, "Unpaired comparison")
    code = source()
    counts = Counter()
    hashes = []
    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, rec in enumerate(pool.map(task, logs(frame), chunksize=32), 1):
            if args.mode == "compare":
                rec, measurements = rec
                results.append(measurements)
            counts.update(k + "/" + v for k, v in rec.items())
            hashes.append(commit(rec))
            if i % 2000 == 0:
                print(i, round(monotonic() - start, 1), flush=True)
    require(len(hashes) == cohort["cases"] and sum(counts.values()) == len(hashes)*22,
            "Incomplete run")
    result = dict(cohort=cohort, technical_counts=counts, decision_digest=key(hashes),
                  python=sys.version.split()[0], code=code)
    if args.mode == "compare":
        require(result["decision_digest"] == prior["decision_digest"]
                and counts == prior["technical_counts"], "Technical decision drift")
        result.update(finish(results))
    result["elapsed_seconds"] = round(monotonic() - start, 2)
    write(target, result)
    print(target, result["elapsed_seconds"], flush=True)


if __name__ == "__main__":
    main()
