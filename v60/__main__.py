"""Local demonstration on the verified development split only."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from v5.graph import ROOT
from .data import logs, select
from .experiment import assignment
from .language import render
from .policy import Review
from . import RULES


def main():
    p = argparse.ArgumentParser(description="Compare release levels on a local dev example")
    p.add_argument("--rule", choices=RULES, default="R15")
    p.add_argument("--home", type=Path, default=ROOT/"results/loan/workflow_v60")
    args = p.parse_args()
    folder = args.home/"inputs"
    frame, cohort = select(folder/"bpic2017_events.parquet",folder/"benchmark_items.json","dev")
    cache = {}
    path = args.home/"dev/language_strict/summary.json"
    if path.exists():
        obj = json.loads(path.read_bytes())
        if obj["selection"] != cohort["selection"]:
            raise ValueError("Different dev cohort")
        cache = obj["arms"]["graph"]["entries"]
    for rows in logs(frame):
        review = Review(rows)
        auditor = assignment(review.graph)
        if review.release(args.rule, auditor)["kind"] != "exact":
            continue
        grants = {
            "P0": replace(auditor, role="operator", purpose="status"),
            "P1": replace(auditor, role="reviewer", purpose="reconcile"),
            "P2": auditor,
            "Revoked": replace(auditor, revoked=True),
        }
        for name, grant in grants.items():
            print(name, render(review.release(args.rule, grant), cache), sep="\n",end="\n\n")
        return
    raise ValueError("No exact dev witness in this scope")


if __name__ == "__main__":
    main()
