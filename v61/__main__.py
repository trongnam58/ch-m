"""Show the same dev case to the same person before and after the upgrade."""
import argparse
import json
from pathlib import Path
from dataclasses import replace

from v60 import RULES
from v60.data import select, logs
from v60.experiment import assignment
from v60.policy import Review as BaseReview
from .policy import Review
from .render import render
from .run import INPUT, OUT


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--inputs",type=Path,default=INPUT)
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--rule",choices=RULES,default="R17")
    args = p.parse_args()
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",
                          args.inputs/"benchmark_items.json","dev")
    path = args.out/"dev/slots/summary.json"
    cache = {}
    if path.exists():
        obj = json.loads(path.read_bytes())
        if obj["selection"]!=cohort["selection"]:
            raise ValueError("Wrong cohort")
        cache = obj["arms"]["graph"]["entries"]
    for rows in logs(frame):
        review = Review(rows)
        g = assignment(review.graph)
        packet = review.release(args.rule,g)
        if "support" not in packet and not (args.rule=="R15" and packet["kind"]=="exact"):
            continue
        print("v6.0 · P2",render(BaseReview.release(review,args.rule,g)),sep="\n")
        print("\nv6.1 · P2",render(packet,cache),sep="\n")
        print("\nv6.1 · P1",render(review.release(args.rule,replace(
            g,role="reviewer",purpose="reconcile")),cache),sep="\n")
        print("\nThu hồi quyền",render(review.release(args.rule,replace(g,revoked=True))),sep="\n")
        return
    raise ValueError("No dev example for this scope")


if __name__ == "__main__":
    main()
