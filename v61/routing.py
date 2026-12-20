"""Secondary experiment: route one whole case to one already-authorized auditor.

No merging of views. All priorities and the losing grant stay on the trusted side.
"""
import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic

from v5.graph import key, sha
from v60 import RULES
from v60.data import select, logs, require
from v60.experiment import assignment, paired
from v60.run import write, commit
from .run import INPUT, OUT, BASE
from .policy import Review
from .verify import verified

SECOND = "v61-independent-reviewer-2"


def profile(review, grant):
    if grant.level(review.graph.case) != "P2":
        raise ValueError("Ineligible auditor")
    view = review.allowed(grant)
    exact, extra = [], []
    for code in RULES:
        packet = review.release(code, grant)
        if "support" in packet:
            require(verified(packet,view), "Bad secondary evidence")
        exact.append(int(packet["kind"] == "exact"))
        extra.append(int("support" in packet))
    return len(view),tuple(exact),tuple(extra)


def choose_pairs(pairs, capacity, method):
    """Quota for B, remaining cases to A. Stable input order breaks ties."""
    if not 0 <= capacity <= len(pairs):
        raise ValueError("Impossible capacity")
    def priority(item):
        n, exact, extra = item
        if method == "fixed":
            return 0,
        if method == "volume":
            return n,
        if method == "proof":
            return sum(exact),sum(extra)
        raise ValueError("Unknown method")
    def delta(i):
        a,b = map(priority,pairs[i])
        return tuple(y-x for x,y in zip(a,b))
    # For exactly capacity switches the top marginal gains maximize the sum.
    chosen = set(sorted(range(len(pairs)),key=delta,reverse=True)[:capacity])
    return [int(i in chosen) for i in range(len(pairs))]


def route(work, capacity):
    """Trusted batch API. Return selected index and that viewer's packets only."""
    pairs = [tuple(profile(r,g) for g in (a,b)) for r,a,b in work]
    selected = choose_pairs(pairs,capacity,"proof")
    return [(i,[r.release(code,(a,b)[i]) for code in RULES])
            for (r,a,b),i in zip(work,selected,strict=True)]


def evaluate(rows):
    r = Review(rows)
    a,b = assignment(r.graph),assignment(r.graph,SECOND)
    yes = tuple(int(r.record["decisions"][c]=="SATISFIED") for c in RULES)
    return commit(r.record["decisions"]), (profile(r,a),profile(r,b)), yes


def compare(pairs, yes):
    size = len(pairs)
    capacity = size//2
    selections = {m:choose_pairs(pairs,capacity,m) for m in ("fixed","volume","proof")}
    records = {m:[p[i] for p,i in zip(pairs,assignment)] for m,assignment in selections.items()}
    result = {}
    for index,name in enumerate((*RULES,"all")):
        def count(record):
            return sum(record) if name=="all" else record[index]
        denoms = [count(y) for y in yes]
        exact = {m:[count(r[1]) for r in data] for m,data in records.items()}
        metrics = {m:sum(x) for m,x in exact.items()}
        metrics.update(yes=sum(denoms),only_A=sum(count(pair[0][1]) for pair in pairs))
        for m in ("fixed","volume"):
            diff = [x-y for x,y in zip(exact["proof"],exact[m])]
            metrics[m+"_gained"] = sum(max(0,d) for d in diff)
            metrics[m+"_lost"] = sum(max(0,-d) for d in diff)
            metrics[m+"_interval"] = paired(list(zip(diff,denoms)),6200+index)
        result[name] = metrics
    return {"assignments_B":capacity,"seed_B":SECOND,"results":result,
            "switches_from_fixed":sum(a!=b for a,b in zip(selections["fixed"],selections["proof"])),
            "max_if_unconstrained":sum(max(sum(a[1]),sum(b[1])) for a,b in pairs)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split",choices=["dev","external"],required=True)
    p.add_argument("--inputs",type=Path,default=INPUT)
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--workers",type=int,default=6,choices=range(1,9))
    args = p.parse_args()
    dest = args.out/args.split
    dest.mkdir(exist_ok=True,parents=True)
    path = dest/"routing.json"
    require(not path.exists(),"Choose fresh output")
    start = monotonic()
    prior = json.loads((BASE/(args.split+".json")).read_bytes())["comparison"]
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",
                          args.inputs/"benchmark_items.json",args.split)
    require(cohort==prior["cohort"],"Cohort mismatch")
    print(cohort["cases"],flush=True)
    pairs, yes, hashes = [], [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        work = (map(evaluate,logs(frame)) if args.workers==1 else
                pool.map(evaluate,logs(frame),chunksize=32))
        for i,(digest,pair,y) in enumerate(work,1):
            hashes.append(digest)
            pairs.append(pair)
            yes.append(y)
            if i%5000==0:
                print(i,round(monotonic()-start,1),flush=True)
    require(key(hashes)==prior["decision_digest"], "Decision drift")
    data = compare(pairs,yes)
    for code in RULES:
        require(data["results"][code]["only_A"]==prior["metrics"][code+"/v60_exact"],
                "Did not recover primary comparison")
    write(path,dict(**data,selection=cohort["selection"],decision_digest=key(hashes),
                    code=sha(Path(__file__).read_bytes().replace(b"\r\n",b"\n")),
                    elapsed_seconds=round(monotonic()-start,2)))
    print(data["results"]["all"],flush=True)


if __name__ == "__main__":
    main()
