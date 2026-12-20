"""Publish aggregate counters, per-template results and audit reproducibility."""
import argparse
import csv
from io import StringIO
import json
from pathlib import Path

from v60 import RULES
from v60.data import require
from v63.engine import digest
from . import OUT, DEST, HERE, BASE
from .routing import ARMS, inputs, labels, read
from .run import FIELDS, PRIMARY, TRIALS, validate

SCOPES = ("base","greedy",*(f"p{p}k{k}" for p,k in TRIALS),"eligible")


def proof_table(data):
    m = data["metrics"]
    rows = []
    for name in SCOPES:
        for code in (*RULES,"all"):
            codes = RULES if code=="all" else (code,)
            def count(k):
                return sum(m[k+"/"+c] for c in codes)
            n,covered = count("yes"),count(name)
            require(count("base")<=covered<=n,"Proof count")
            row = dict(split=data["cohort"]["split"],scope=name,rule=code,satisfied=n,
                       direct=covered,gain=covered-count("base"),
                       pct=round(100*covered/n,4) if n else "",
                       extra_events="",cases_changed="",multiple_gains="")
            if code=="all" and name!="eligible":
                row.update(extra_events=m.get(name+"/extra",0),
                           cases_changed=m.get(name+"/cases",0),
                           multiple_gains=m.get(name+"/multiple",0))
            rows.append(row)
    return rows


def templates(data):
    x = inputs()
    gold = labels()
    rows = []
    for scope in ("base",PRIMARY):
        for arm in ARMS:
            for q,t in x.items():
                tag = arm+"-"+q
                pred = data["intents"][tag]
                code,kind = gold[q]
                row = dict(split=data["cohort"]["split"],scope=scope,arm=arm,bank=q[0],id=q,
                           text=t,rule=code,target=kind,predicted=pred["intent"],cue=pred["cue"],
                           correct=int(pred["intent"]==kind),n=data["cohort"]["cases"])
                row.update({k:data[scope][tag+"/"+k] for k in FIELDS})
                rows.append(row)
    return rows


def summarize(rows):
    groups = {}
    for row in rows:
        key = ("split","scope","arm","bank")
        for category in ("all",row["target"]):
            ident = tuple(row[k] for k in key)+(category,)
            m = groups.setdefault(ident,dict(zip((*key,"target"),ident)))
            for field in ("questions","correct","n",*FIELDS):
                m[field] = m.get(field,0)+(1 if field=="questions" else row[field])
    for m in groups.values():
        m["ref_pct"] = (round(100*m["matched_refs"]/m["has_refs"],4) if m["has_refs"] else "")
    return list(groups.values())


def as_csv(rows):
    stream = StringIO()
    writer = csv.DictWriter(stream,fieldnames=rows[0],lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def as_json(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n"


def build(files):
    proofs,records = [],[]
    for split in ("external","dev"):
        data = validate(files[split],read(BASE/(split+".json")),files["case"])
        for name,h in data["code"].items():
            require(digest(HERE/name)==h,"Changed file "+name)
        proofs.extend(proof_table(data))
        records.extend(templates(data))
    totals = summarize(records)
    for m in totals:
        if (m["split"]=="external" and m["scope"]=="base" and
                m["target"]=="all" and m["bank"]!="B"):
            print(m["bank"],m["arm"],m["correct"],m["matched_refs"],m["has_refs"],m["ref_pct"])
    for p in proofs:
        if p["split"]=="external" and p["rule"]=="all":
            print(p["scope"],p["direct"],p["pct"],p["extra_events"])
    manifest = {p.name:digest(p) for p in HERE.iterdir() if p.suffix in (".py",".txt",".json")}
    return {n+".json":as_json(obj) for n,obj in files.items()} | {
        "manifest.json":as_json(manifest),"proofs.csv":as_csv(proofs),
        "questions.csv":as_csv(records),"metrics.csv":as_csv(totals)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--dest",type=Path,default=DEST)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    source = args.dest if args.verify else args.out
    results = build({n:read(source/(n+".json")) for n in ("dev","external","case")})
    args.dest.mkdir(exist_ok=True,parents=True)
    for n,body in results.items():
        path = args.dest/n
        if args.verify or path.exists():
            require(path.read_text(encoding="utf8")==body,"Result mismatch "+n)
        else:
            with path.open("x",encoding="utf8",newline="\n") as f:
                f.write(body)
    print("Verified" if args.verify else "Prepared",len(results),"files")


if __name__=="__main__":
    main()
