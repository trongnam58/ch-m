"""Reconstruct the tables from filtered public proposals and aggregate P2 counters."""
import argparse
import csv
from io import StringIO
import json
from pathlib import Path

from v60 import RULES
from v60.data import require
from v63.engine import digest
from .bpic import ARMS
from .live import DEST, OUT, HERE, run
from .scores import cases, load, paired, policy, summarize


def as_csv(rows):
    stream = StringIO()
    writer = csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def as_json(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n"


def totals(rows):
    return [dict(split=s,arm=a,questions=len(part),
                 **{f:sum(r[f] for r in part) for f in
                    ("exact","n","match","has_refs","matched_refs","withheld")})
            for s in ("external","dev") for a in ARMS
            for part in [[r for r in rows if r["split"]==s and r["arm"]==a]]]


def build(raw):
    p = policy(raw["policy"])
    m = summarize(p)
    stats = paired(p)
    c = [r for split in ("external","dev") for r in cases(raw[split],raw["case"],split)]
    cm = totals(c)
    inputs = {name+".json":as_json(obj) for name,obj in raw.items()}
    metrics = raw["external"]["metrics"]
    n = raw["external"]["cohort"]["cases"]
    proof = [dict(rule=k,n=n,satisfied=metrics["yes/"+k],direct=metrics["direct/"+k])
             for k in RULES]
    for r in m:
        print(r["split"],r["arm"],"exact",r["exact"],"joint",r["joint"],
              "refused",r["refused"],"combined",r["combined"])
    return inputs | {"answers.csv":as_csv(p),"metrics.csv":as_csv(m),
                     "paired.json":as_json(stats),"bpic.csv":as_csv(c),
                     "bpic_metrics.csv":as_csv(cm),"direct.csv":as_csv(proof),
                     "manifest.json":as_json({f.name:digest(f) for f in HERE.iterdir()
                                              if f.suffix in (".py",".txt",".json")})}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--dest",type=Path,default=DEST)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    if args.verify:
        raw = {n:load(args.dest/(n+".json")) for n in ("policy","case","dev","external")}
    else:
        raw = {n:run(n,args.out/"live") for n in ("policy","case")}
        raw.update({n:load(args.out/(n+".json")) for n in ("dev","external")})
    results = build(raw)
    args.dest.mkdir(parents=True,exist_ok=True)
    for name,body in results.items():
        path = args.dest/name
        if args.verify or path.exists():
            require(path.read_text(encoding="utf8")==body,"Result mismatch "+name)
        else:
            with path.open("x",encoding="utf8",newline="\n") as f:
                f.write(body)
    print("Verified" if args.verify else "Prepared",len(results),"files")


if __name__=="__main__":
    main()
