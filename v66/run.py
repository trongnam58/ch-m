"""Run v6.5 and v6.6 on the identical JSON. Score only after prediction."""
import argparse
from collections import Counter
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path
from . import ROOT, SOURCE, DEST
from .audit import restrict

HERE = Path(__file__).parent
ARMS = ("v65","v65_fallback","attributes","trace","no_text","scope_shortcut","v66","robust")
CLASSES = ("ENTAILED","CONTRADICTED","BASELESS")


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def read(dev=False):
    config = json.loads((HERE/"protocol.json").read_bytes())
    binary = SOURCE.read_bytes()
    require(hashlib.sha256(binary).hexdigest()==config["dataset_sha256"],"Input hash mismatch")
    items = json.loads(binary)
    require(len(items)==len({x["events"][0]["case:concept:name"] for x in items})==300,"Cases")
    require(Counter(q["dataset_split"] for q in items)==Counter(dev=150,heldout_test=150),"Splits")
    if dev:
        return [q for q in items if q["dataset_split"]=="dev"]
    return items


def predict(events,code,text):
    from qa.score_v65_labels import predict as old
    from v5.graph import catalog
    from .bounds import SKIP, GAP
    from .policy import classify
    prior = old(code,events)
    mapped = catalog().get(code)
    label,robust = classify(events,code,text)
    fixed = label.label if mapped else SKIP
    no_text = fixed if mapped else classify(events,code)[0].label
    attr = fixed if mapped and mapped.template=="Existence" else SKIP
    native = prior["decision"] if prior["decision"] in CLASSES else SKIP
    return dict(rule=code,core=int(mapped is not None),qa=prior["in_qa"],
                v65_state=prior["state"],v65=native,v65_fallback=GAP if native==SKIP else native,
                attributes=attr,trace=fixed,no_text=no_text,
                scope_shortcut=fixed if mapped else GAP,
                v66=label.label,robust=robust.label,
                reason=label.reason,robust_reason=robust.reason)


def run(items):
    inputs = [(q["events"],q["rule_id"],q["retrieved_chunk"].get("text","")) for q in items]
    results = []
    for n,(events,code,text) in enumerate(inputs,1):
        results.append(predict(events,code,text))
        if n%100==0:
            print("processed",n,flush=True)
    rows = []
    for i,(item,result) in enumerate(zip(items,results,strict=True),1):
        require(item["rule_id"]==result["rule"] and item["ground_truth_label"] in CLASSES,"Join error")
        rows.append(dict(row=i,split=item["dataset_split"],**result,gold=item["ground_truth_label"]))
    return rows


def pct(x,n):
    return round(100*x/n,5) if n else "NA"


def score(group,arm):
    yes,no,gap = CLASSES
    counts = Counter((r["gold"],r[arm]) for r in group)
    require(all(a in CLASSES and b in (*CLASSES,"NO_OUTPUT") for a,b in counts),"Invalid verdict")
    classes = []
    for label in CLASSES:
        actual = sum(n for (a,b),n in counts.items() if a==label)
        pred = sum(n for (a,b),n in counts.items() if b==label)
        tp = counts[label,label]
        classes.append(dict(label=label,support=actual,predicted=pred,tp=tp,
                            precision=tp/pred if pred else 0,recall=tp/actual if actual else 0,
                            f1=2*tp/(actual+pred) if actual+pred else 0,
                            **{v:counts[label,v] for v in (*CLASSES,"NO_OUTPUT")}))
    n = len(group)
    correct = sum(x["tp"] for x in classes)
    present = [x["f1"] for x in classes if x["support"]]
    issued = sum(x["predicted"] for x in classes)
    decisive = sum(x["predicted"] for x in classes[:2])
    n_binary = sum(x["support"] for x in classes[:2])
    refused = sum(counts[a,b] for a in (yes,no) for b in (gap,"NO_OUTPUT"))
    metrics = dict(n=n,correct=correct,accuracy=pct(correct,n),
                   macro_f1=round(sum(present)/len(present),6),gold_classes=len(present),
                   no_output=n-issued,decisive=decisive,coverage=pct(decisive,n),
                   accuracy_decisive=pct(counts[yes,yes]+counts[no,no],decisive),
                   false_compliance=counts[no,yes],false_violation=counts[yes,no],
                   false_refusals=refused,false_refusal_pct=pct(refused,n_binary))
    return metrics,classes


def tables(rows):
    groups = {"all":rows,"core":[x for x in rows if x["core"]],
              "outside":[x for x in rows if not x["core"]],
              "qa":[x for x in rows if x["qa"]]}
    for split in ("dev","heldout_test"):
        g = [r for r in rows if r["split"]==split]
        if g:
            groups[split] = g
            groups[split+"_core"] = [r for r in g if r["core"]]
    metrics,classes,rules = [],[],[]
    for name,part in groups.items():
        if not part:
            continue
        for arm in ARMS:
            m,c = score(part,arm)
            metrics.append(dict(group=name,arm=arm,**m))
            classes.extend(dict(group=name,arm=arm,**r) for r in c)
    for code in sorted({r["rule"] for r in rows}):
        part = [r for r in rows if r["rule"]==code]
        rules.append(dict(rule=code,split=part[0]["split"],n=len(part),
                          **{a:score(part,a)[0]["correct"] for a in ARMS},
                          unstable=sum(r["v66"]!=r["robust"] for r in part)))
    return dict(items=rows,metrics=metrics,classes=classes,rules=rules)


def as_csv(rows):
    f = StringIO()
    writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true")
    parser.add_argument("--dev",action="store_true")
    args = parser.parse_args()
    seen = restrict()
    items = read(args.dev)
    rows = run(items)
    require(seen=={SOURCE},"Unexpected dataset")
    output = tables(rows)
    for row in output["metrics"]:
        if row["group"] in ("all","heldout_test","core"):
            print(row["group"],row["arm"],row["correct"],row["n"],row["accuracy"],row["macro_f1"])
    if args.dev:
        return
    require(Counter(r["gold"] for r in rows)==Counter(dict.fromkeys(CLASSES,100)),"Label counts")
    manifest = {str(path.relative_to(ROOT).as_posix()):digest(path) for path in
                [*HERE.glob("*.py"),HERE/"protocol.json",ROOT/"qa/score_v65_labels.py"]}
    files = {k+".csv":as_csv(v) for k,v in output.items()}
    files["manifest.json"] = json.dumps(manifest,sort_keys=True,indent=2)+"\n"
    DEST.mkdir(exist_ok=True,parents=True)
    for name,body in files.items():
        path = DEST/name
        if args.verify or path.exists():
            require(path.read_text(encoding="utf8")==body,"Result changed: "+name)
        else:
            with path.open("x",encoding="utf8",newline="\n") as f:
                f.write(body)
    print("Verified" if args.verify else "Prepared",len(files),"files")


if __name__=="__main__":
    main()
