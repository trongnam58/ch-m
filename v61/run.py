"""Paired read-only evaluation. The v6.0 replay must match the published baseline."""
import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from time import monotonic

from v5.graph import ROOT, CREATE, LINKABLE, key, sha
from v60 import RULES
from v60.data import select, logs, require
from v60.experiment import assignment, paired, decoded
from v60.policy import Review as Frozen
from v60.run import commit, write, source
from .policy import Review
from .verify import verified

BASE = ROOT / "research/iciit2027/v60"
INPUT = ROOT / "results/loan/workflow_v60/inputs"
OUT = ROOT / "results/loan/workflow_v61"


def access(g, grant, percent):
    if percent == 50:
        return grant
    ids = set()
    for e in g.events:
        if not e.eid:
            continue
        if e.act == CREATE or e.act in LINKABLE:
            item = ("offer", e.owner)
        elif e.act == "W_Call after offers":
            item = ("call", e.eid)
        else:
            ids.add(e.eid)
            continue
        if int(key("v60-scope-1", g.case, *item)[:8], 16) < 2**32 * percent // 100:
            ids.add(e.eid)
    return replace(grant, events=frozenset(ids))


def evaluate(rows):
    r = Review(rows)
    grant = assignment(r.graph)
    totals = Counter()
    for percent in (50, 25, 75):
        g = access(r.graph, grant, percent)
        view = r.allowed(g)
        for code in RULES:
            old = Frozen.release(r, code, g)
            new = r.release(code, g)
            require(old == {k:v for k,v in new.items() if k != "support"}, "Proof drift")
            state = old["status"]
            prefix = f"{percent}/{code}/"
            if percent == 50:
                totals[f"{code}/P2/{state}/{old['kind']}"] += 1
                for level, role, purpose in (("P0","operator","status"),("P1","reviewer","reconcile")):
                    other = replace(g,role=role,purpose=purpose)
                    packet = r.release(code,other)
                    require(packet == Frozen.release(r,code,other), "Scope expansion")
                    totals[f"{code}/{level}/{state}/{packet['kind']}"] += 1
                for bad in (replace(g,acted=True),replace(g,revoked=True),replace(g,case=""),
                            replace(g,assigned=False),replace(g,purpose="other")):
                    require(r.release(code,bad) == {"kind":"withheld"}, "Denial failed")
                    totals["denials"] += 1
            if state == "INACTIVE":
                continue
            totals[prefix+"active"] += 1
            if state == "SATISFIED":
                totals[prefix+"yes"] += 1
            if old["kind"] == "exact":
                require(decoded(new,view) and "support" not in new, "Bad exact")
                totals[prefix+"exact"] += 1
            if "support" in new:
                s = new["support"]
                require(verified(new, view), "Failed witness validation")
                totals[prefix+s["scope"]] += 1
                totals[prefix+"added"] += 1
                if percent == 50:
                    totals[code+"/facts/"+s["fact"]+"/"+state] += 1
                    for i in range(len(s["refs"])):
                        changed = s | {"refs":s["refs"][:i]+s["refs"][i+1:]}
                        require(not verified(new | {"support":changed},view), "Incomplete witness")
                        totals["truncated_rejected"] += 1
                    if s["scope"] == "diagnostic":
                        tasks = r.record["pending"][code]["tasks"]
                        ids = {view[int(x["ref"][1:])-1].uid for x in s["refs"]}
                        if any(t["event"] in ids for t in tasks):
                            totals[code+"/queue_overlap"] += 1
    return r.record["decisions"], dict(totals)


def finish(records):
    totals = Counter()
    for row in records:
        totals.update(row)
    intervals = {}
    for i, name in enumerate((*RULES,"all")):
        prefixes = ["50/"+k+"/" for k in (RULES if name=="all" else (name,))]
        intervals[name] = paired([(sum(r.get(p+"added",0) for p in prefixes),
                                   sum(r.get(p+"active",0) for p in prefixes))
                                  for r in records], 6100+i)
    return totals,intervals


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split",choices=["dev","external"],required=True)
    p.add_argument("--inputs",type=Path,default=INPUT)
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--workers",type=int,default=6,choices=range(1,9))
    args = p.parse_args()
    dest = args.out / args.split
    dest.mkdir(parents=True,exist_ok=True)
    path = dest / "compare.json"
    require(not path.exists(), "Choose fresh directory")
    start = monotonic()
    prior = json.loads((BASE/(args.split+".json")).read_bytes())["comparison"]
    frozen = source()
    require(all(frozen.get(k)==v for k,v in prior["code"].items()), "v60 drift")
    code = {name:sha(Path(__file__).with_name(name).read_bytes().replace(b"\r\n",b"\n"))
            for name in ("policy.py","run.py","verify.py","__init__.py")}
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",
                          args.inputs/"benchmark_items.json",args.split)
    require(prior["cohort"] == cohort, "Cohort drift")
    print(cohort,flush=True)
    hashes, records, counts = [], [], Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        work = (map(evaluate,logs(frame)) if args.workers==1
                else pool.map(evaluate,logs(frame),chunksize=32))
        for i,(dec,data) in enumerate(work,1):
            hashes.append(commit(dec))
            records.append(data)
            counts.update(k+"/"+v for k,v in dec.items())
            if i%2500==0:
                print(i,round(monotonic()-start,1),flush=True)
    require(len(hashes)==cohort["cases"] and key(hashes)==prior["decision_digest"]
            and counts==prior["technical_counts"], "Decision drift")
    totals,ci = finish(records)
    def matrix(d):
        return {k:v for k,v in d.items() if len(k.split("/"))==4 and
                k.split("/")[1] in ("P0","P1","P2")}
    require(matrix(prior["metrics"])==matrix(totals), "v60 replay differed")
    write(path,dict(cohort=cohort,decision_digest=key(hashes),technical_counts=counts,
                    assignment="v60-scope-1",code=code,python=sys.version.split()[0],
                    metrics=totals,paired=ci,workers=args.workers,
                    elapsed_seconds=round(monotonic()-start,2)))
    print(path,ci["all"],flush=True)


if __name__ == "__main__":
    main()
