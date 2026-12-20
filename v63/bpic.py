"""Apply predicted intents to real authorized cases. Report only aggregate agreement."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
import json
from pathlib import Path
from time import monotonic

from v5.graph import key
from v60 import RULES
from v60.data import select, logs, require
from v60.experiment import assignment
from v60.run import commit, write
from v61.policy import Review
from v61.run import INPUT
from v62.proof import obligations, covers
from .audit import case_labels
from .caseqa import parse_intent, respond
from .engine import HERE, OUT, OLD, digest, questions
from .live import public_prompt, MODEL

TASKS = ()


def init(tasks):
    global TASKS
    TASKS = tasks


def tasks_for(path):
    data = json.loads(path.read_bytes())
    texts = questions("case_vi.txt")
    msgs,fmt = public_prompt("case",list(texts))
    require(key(MODEL,msgs,fmt)==data["pin"],"Different case prompt")
    parsed = {i:parse_intent(t,data["entries"][i]) for i,t in texts.items()}
    gold = case_labels()
    return [(i,parsed[i],*gold[i]) for i in texts]


def evaluate(rows):
    review = Review(rows)
    g = assignment(review.graph)
    view = review.allowed(g)
    packets = {c:review.release(c,g) for c in RULES}
    proofs = obligations(review)
    counts = Counter()
    for c,packet in packets.items():
        exact = packet["kind"]=="exact"
        require(covers(proofs.get(c),g.events)==exact,"Direct proof drift")
        counts["direct/"+c] += int(exact)
        counts["yes/"+c] += int(packet["status"]=="SATISFIED")
        require(review.release(c,replace(g,revoked=True))=={"kind":"withheld"},"Revocation")
    for qid,pred,code,kind in TASKS:
        packet = packets[code]
        result = respond(pred,packets[pred.code],view,proofs) if pred else {"kind":"withheld"}
        # Reference: frozen status or the exact disclosure of v6.2, no new authorization.
        expected_refs = []
        if kind=="status":
            expected = review.record["decisions"][code]
        elif kind=="exact":
            expected = packet["kind"]=="exact"
            expected_refs = packet.get("evidence",[])
        else:
            expected = packet.get("support",{}).get("scope")==kind
            if expected:
                expected_refs = [packet["support"]["refs"]]
        expected_packet = dict(rule=code,kind=kind,answer=expected,refs=expected_refs)
        counts[qid+"/match"] += int(result==expected_packet)
        counts[qid+"/withheld"] += int(result["kind"]=="withheld")
        counts[qid+"/has_refs"] += int(bool(expected_refs))
        counts[qid+"/matched_refs"] += int(bool(expected_refs) and result==expected_packet)
    return commit(review.record["decisions"]),dict(counts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split",choices=["dev","external"],required=True)
    p.add_argument("--inputs",default=INPUT,type=Path)
    p.add_argument("--out",default=OUT,type=Path)
    p.add_argument("--workers",type=int,default=7,choices=range(1,9))
    args = p.parse_args()
    start = monotonic()
    prior = json.loads((OLD/(args.split+".json")).read_bytes())
    cfg = args.out/"live/case_0.json"
    tasks = tasks_for(cfg)
    dest = args.out/args.split
    dest.mkdir(exist_ok=True,parents=True)
    path = dest/"case.json"
    require(not path.exists(),"Use fresh directory")
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",args.inputs/"benchmark_items.json",args.split)
    require(cohort==prior["cohort"],"Cohort mismatch")
    print(cohort["cases"],cohort["events"],flush=True)
    init(tasks)
    hashes,counts = [],Counter()
    with (ProcessPoolExecutor(max_workers=args.workers,initializer=init,initargs=(tasks,))
          if args.workers>1 else nullcontext()) as pool:
        work = pool.map(evaluate,logs(frame),chunksize=32) if pool else map(evaluate,logs(frame))
        for j,(h,stats) in enumerate(work,1):
            hashes.append(h)
            counts.update(stats)
            if j%5000==0:
                print(j,round(monotonic()-start,1),flush=True)
    require(len(hashes)==cohort["cases"] and key(hashes)==prior["decision_digest"],"Label drift")
    for c in RULES:
        for k in ("yes","direct"):
            require(counts[k+"/"+c]==prior["metrics"][c+"/"+k],"v6.2 mismatch")
    data = dict(cohort=cohort,decision_digest=key(hashes),metrics=counts,
                elapsed_seconds=round(monotonic()-start,2),predictions=json.loads(cfg.read_bytes())["entries"],
                code={n:digest(HERE/n) for n in ("bpic.py","caseqa.py","case_vi.txt","case_gold.txt","engine.py")})
    write(path,data)
    print(sum(counts[q+"/match"] for q,*_ in tasks),len(tasks)*len(hashes),flush=True)


if __name__=="__main__":
    main()
