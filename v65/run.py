"""Paired BPIC2017 replay. The only simulated approvals are in this experiment."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from time import monotonic

from v5.graph import key, CREATE, ACCEPT, SENT, ONLINE
from v52.controls import YES
from v60 import RULES
from v60.data import select, logs, require
from v60.experiment import assignment, paired
from v60.run import commit, write
from v61.policy import Review, CALL
from v61.run import INPUT
from v62.allocation import simulate_pool
from v62.proof import obligations, covers
from v63.caseqa import respond
from v63.engine import digest
from . import BASE, HERE, OUT
from .completion import Approval, select_grant, certify
from .routing import read, build, expected

TRIALS = ((50,2),(50,1),(50,3),(25,2),(75,2),(100,2))
PRIMARY = "p50k2"
TASKS = ()
SUBJECT = "simulated-auditor"


def init(tasks):
    global TASKS
    TASKS = tasks


def score_packets(review,certified,proofs):
    packets,view = certified
    # Repeated phrasings mapping to the same intent share the same local answer.
    answers = {None:{"kind":"withheld"}}
    gold = {}
    results = []
    for _,pred,target in TASKS:
        if pred not in answers:
            answers[pred] = respond(pred,packets[pred.code],view,proofs)
        if target not in gold:
            gold[target] = expected(review,packets,*target)
        ref = bool(gold[target].get("refs"))
        out = answers[pred]
        ok = out==gold[target]
        results.extend((int(ok),int(ref),int(ok and ref),int(out["kind"]=="withheld"),
                        int(not ok and bool(out.get("refs")))))
    return tuple(results)


def priority(graph,base,pool,n):
    """Control at the optimizer's realized number of extras, without inspecting rules."""
    order = {CREATE:0,ACCEPT:1,SENT:2,ONLINE:2,CALL:3}
    def rank(eid):
        event = graph.one(eid)
        return order.get(event.act,4),event.life!="complete",eid
    selected = frozenset(sorted(pool-base.events,key=rank)[:n])
    return replace(base,events=base.events|selected)


def evaluate(rows):
    review = Review(rows)
    graph = review.graph
    base = assignment(graph)
    proofs = obligations(review)
    stats = Counter()
    cache = {}

    def snapshot(grant):
        if grant.events not in cache:
            cache[grant.events] = certify(review,grant,proofs)
        return cache[grant.events]

    original = snapshot(base)
    direct = set()
    for code,p in original[0].items():
        require((p["status"]==YES)==(code in proofs),"Incomplete obligations")
        stats["yes/"+code] = int(p["status"]==YES)
        stats["base/"+code] = int(p["kind"]=="exact")
        if p["kind"]=="exact":
            direct.add(code)
        require(review.release(code,replace(base,revoked=True))=={"kind":"withheld"},"Revoked")

    def count(name,choice):
        require(base.events<=choice.events,"Original event lost")
        delta = choice.events-base.events
        stats[name+"/extra"] = len(delta)
        stats[name+"/cases"] = int(bool(delta))
        packets,view = snapshot(choice)
        gain = 0
        for c in RULES:
            ok = packets[c]["kind"]=="exact"
            require(c not in direct or ok,"Original proof lost")
            require(packets[c]["status"]==original[0][c]["status"],"Changed status")
            stats[name+"/"+c] = int(ok)
            gain += int(ok and c not in direct)
        if name!="greedy":
            require(bool(gain)==bool(delta),"Non-minimal plan")
        stats[name+"/multiple"] = int(gain>1)
        return gain

    pools = {pct:simulate_pool(graph,base,pct) for pct in (25,50,75,100)}
    for code in RULES:
        stats["eligible/"+code] = int(covers(proofs.get(code),pools[50]))
    gains = {}
    for pct,k in TRIALS:
        name = f"p{pct}k{k}"
        pool = pools[pct]
        approval = Approval(SUBJECT,graph.revision,base,pool,k)
        choice = select_grant(review,base,SUBJECT,approval,proofs)
        require(choice.events<=pool and len(choice.events-base.events)<=k,"Budget")
        gains[name] = count(name,choice)
        if name==PRIMARY:
            main = choice
            naive = priority(graph,base,pool,len(choice.events-base.events))
            require(count("greedy",naive)<=gains[name],"Suboptimal choice")
    require(gains["p50k1"]<=gains[PRIMARY]<=gains["p50k3"] and
            gains["p25k2"]<=gains[PRIMARY]<=gains["p75k2"]<=gains["p100k2"],"Monotonicity")
    fixed = score_packets(review,original,proofs)
    extra = score_packets(review,snapshot(main),proofs) if base!=main else fixed
    return commit(review.record["decisions"]),dict(stats),fixed,extra


FIELDS = ("match","has_refs","matched_refs","withheld","wrong_refs")


def unpack(tasks,counters):
    return {tag+"/"+field:int(counters[j*len(FIELDS)+k])
            for j,(tag,*_) in enumerate(tasks) for k,field in enumerate(FIELDS)}


def validate(data,prior,saved):
    tasks,summary = build(saved)
    require(summary==data["intents"] and data["decision_digest"]==prior["decision_digest"]
            and data["cohort"]==prior["cohort"],"Cohort, decision or intent drift")
    m = data["metrics"]
    for c in RULES:
        require(m["yes/"+c]==prior["metrics"]["yes/"+c] and
                m["base/"+c]==prior["metrics"]["direct/"+c],"Baseline drift")
        require(m["base/"+c]<=m[PRIMARY+"/"+c]<=m["eligible/"+c]<=m["yes/"+c],"Bound")
    for key0,number in prior["metrics"].items():
        if key0.startswith("v64-"):
            require(data["base"][key0]==number,"Baseline routing drift "+key0)
    require(m[PRIMARY+"/extra"]==m["greedy/extra"],"Unequal event counts")
    n = data["cohort"]["cases"]
    for name in ("base",PRIMARY):
        counts = data[name]
        for tag,pred,(code,kind) in tasks:
            refs = counts[tag+"/has_refs"]
            require(refs==counts["v64-"+tag.split("-")[1]+"/has_refs"],"Reference drift")
            ok = (pred.kind==kind and pred.code==code) if pred else kind=="unknown"
            require(0<=refs<=n and counts[tag+"/match"]==n*ok and
                    counts[tag+"/matched_refs"]==refs*ok and
                    counts[tag+"/withheld"]==n*(pred is None),"Packet mismatch")
            if kind=="exact":
                require(refs==m[name+"/"+code],"Missing complete proof")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split",choices=["dev","external"],required=True)
    parser.add_argument("--inputs",type=Path,default=INPUT)
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--workers",type=int,default=7,choices=range(1,9))
    args = parser.parse_args()
    path = args.out/(args.split+".json")
    require(not path.exists(),"Choose a fresh directory")
    saved = read(args.out/"case.json")
    prior = read(BASE/path.name)
    tasks,summary = build(saved)
    start = monotonic()
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",args.inputs/"benchmark_items.json",args.split)
    require(cohort==prior["cohort"],"Cohort drift")
    print(cohort["cases"],cohort["events"],flush=True)
    init(tasks)
    hashes,values = [],[]
    combined = Counter()
    size = len(tasks)*len(FIELDS)
    import numpy as np
    fixed = np.zeros(size,dtype=np.int64)
    extra = fixed.copy()
    with (ProcessPoolExecutor(max_workers=args.workers,initializer=init,initargs=(tasks,))
          if args.workers>1 else nullcontext()) as pool:
        work = pool.map(evaluate,logs(frame),chunksize=24) if pool else map(evaluate,logs(frame))
        for j,(h,stats,base,conditional) in enumerate(work,1):
            hashes.append(h)
            combined.update(stats)
            fixed += base
            extra += conditional
            values.append(tuple(sum(stats[k+"/"+c] for c in RULES)
                                for k in ("yes","base",PRIMARY,"greedy")))
            if j%5000==0:
                print(j,round(monotonic()-start,1),flush=True)
    require(len(hashes)==cohort["cases"],"Missing cases")
    ci = {k:paired([(v[2]-v[j],v[0]) for v in values],6500+j)
          for j,k in ((1,"vs_base"),(3,"vs_greedy"))}
    data = dict(cohort=cohort,decision_digest=key(hashes),metrics=combined,
                paired=ci,intents=summary,base=unpack(tasks,fixed),p50k2=unpack(tasks,extra),
                elapsed_seconds=round(monotonic()-start,2),
                code={name:digest(HERE/name) for name in ("intent.py","cases.txt","labels.txt",
                      "completion.py","routing.py","run.py","live.py","service.py","protocol.json")})
    write(path,validate(data,prior,saved))
    print("yes, base, primary, control",np.sum(values,axis=0),ci,flush=True)


if __name__=="__main__":
    main()
