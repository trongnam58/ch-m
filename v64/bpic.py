"""Paired P2 replay. The unchanged v6.3 evaluator receives intents, never question gold as inputs to inference."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
import json
from pathlib import Path
from time import monotonic

from v5.graph import key
from v60.data import select, logs, require
from v60.run import write
from v61.run import INPUT
from v63 import bpic as prior
from v63.audit import case_labels
from v63.caseqa import parse_intent, Intent
from v63.engine import questions, digest
from .live import HERE, OLD, OUT, texts, check
from .parser import case_prediction

ARMS = ("v63","local","v64")


def gold_cases():
    entries = [s.split() for s in (HERE/"cases_gold.txt").read_text(encoding="utf8").splitlines()]
    result = {i:(code,kind) for i,code,kind in entries}
    require(len(entries)==len(result)==32 and set(result)==set(texts("case")),"Case bank")
    require(Counter(k for c,k in result.values())==
            Counter(status=8,exact=8,diagnostic=8,partial=8),"Intent balance")
    for i,t in texts("case").items():
        code,kind = result[i]
        require(parse_intent(t,{"intent":kind})==Intent(code,kind),"Code mismatch")
    require(not set(texts("case").values())&set(questions("case_vi.txt").values()),"Duplicate")
    return result


def prepare_cases(raw,archive):
    proposals = check("case",raw) | archive["predictions"]
    labels = gold_cases() | case_labels()
    tasks,summary = [],{}
    for arm in ARMS:
        summary[arm] = {}
        for q,t in (texts("case") | questions("case_vi.txt")).items():
            hint = proposals[q]
            obj = hint if arm=="v63" else case_prediction(t,hint if arm=="v64" else None)
            pred = parse_intent(t,obj)
            summary[arm][q] = pred.kind if pred else "unknown"
            tasks.append((arm+"-"+q,pred,*labels[q]))
    return tasks,summary


def validate(data,archive,raw):
    require(data["cohort"]==archive["cohort"] and data["decision_digest"]==archive["decision_digest"],
            "Dataset or decision drift")
    counts = data["metrics"]
    n = data["cohort"]["cases"]
    for k,v in archive["metrics"].items():
        require(counts[("v63-"+k if k.startswith("B") else k)]==v,"v6.3 mismatch: "+k)
    tasks,summary = prepare_cases(raw,archive)
    require(data["intents"]==summary,"Intent drift")
    for ident,pred,code,kind in tasks:
        ref = counts[ident+"/has_refs"]
        require(0<=ref<=n and ref==counts["v63-"+ident.split("-")[1]+"/has_refs"],"Citations")
        require(counts[ident+"/match"]==(n if pred==Intent(code,kind) else 0) and
                counts[ident+"/matched_refs"]==(ref if pred==Intent(code,kind) else 0),"Packet drift")
    return data


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split",choices=["dev","external"],required=True)
    p.add_argument("--inputs",default=INPUT,type=Path)
    p.add_argument("--out",default=OUT,type=Path)
    p.add_argument("--workers",type=int,default=7,choices=range(1,9))
    args = p.parse_args()
    start = monotonic()
    archive = json.loads((OLD/(args.split+".json")).read_bytes())
    raw = json.loads((args.out/"live/case.json").read_bytes())
    tasks,summary = prepare_cases(raw,archive)
    path = args.out/(args.split+".json")
    require(not path.exists(),"Use a fresh output directory")
    frame,cohort = select(args.inputs/"bpic2017_events.parquet",args.inputs/"benchmark_items.json",args.split)
    require(cohort==archive["cohort"],"Cohort mismatch")
    print(cohort["cases"],cohort["events"],flush=True)
    prior.init(tasks)
    hashes,counts = [],Counter()
    with (ProcessPoolExecutor(max_workers=args.workers,initializer=prior.init,initargs=(tasks,))
          if args.workers>1 else nullcontext()) as pool:
        work = (pool.map(prior.evaluate,logs(frame),chunksize=32)
                if pool else map(prior.evaluate,logs(frame)))
        for j,(h,stats) in enumerate(work,1):
            hashes.append(h)
            counts.update(stats)
            if j%5000==0:
                print(j,round(monotonic()-start,1),flush=True)
    require(len(hashes)==cohort["cases"],"Coverage")
    data = dict(cohort=cohort,decision_digest=key(hashes),metrics=counts,intents=summary,
                elapsed_seconds=round(monotonic()-start,2),
                code={n:digest(HERE/n) for n in ("bpic.py","parser.py","cases.txt","cases_gold.txt")})
    write(path,validate(data,archive,raw))
    for arm in ARMS:
        print(arm,sum(counts[arm+"-"+q+"/match"] for q in texts("case")),32*len(hashes))


if __name__=="__main__":
    main()
