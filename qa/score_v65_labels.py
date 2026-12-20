"""Independent audit of frozen v6.5 on one JSON file. No other event source or model."""
import argparse
from collections import Counter
from hashlib import sha256
import csv
import io
import json
from pathlib import Path

from v5.graph import ROOT, CASE, LIFE
from v60 import RULES
from v60.experiment import assignment
from v61.policy import Review
from v62.proof import obligations
from v65.completion import certify

SOURCE = ROOT / "data/interim/neuron_symbolic_MDE/benchmark_items.json"
PIN = "07a21e5cbde19eee541b42bd454052d264dc7925c4d8ca4731ea8ea9efdc69d7"
DEST = ROOT / "research/iciit2027/v65_labels"
CLASSES = ("ENTAILED","CONTRADICTED","BASELESS")
# Deliberately leave inactivity, conflict and absence of an implementation unresolved.
MATCH = {"SATISFIED":"ENTAILED","VIOLATION":"CONTRADICTED"}
STATES = ("SATISFIED","VIOLATION","UNKNOWN","INACTIVE","CONFLICT","UNSUPPORTED")


def check(condition,message):
    if not condition:
        raise ValueError(message)


def infer(events):
    """The deployed decision layer receives only the unmodified event sequence."""
    review = Review(events)
    states = review.record["decisions"]
    packets,_ = certify(review,assignment(review.graph),obligations(review))
    check(len(states)==22 and set(packets)==set(RULES),"Unexpected v6.5 output")
    check(all(states[c]==p["status"] for c,p in packets.items()),"P2 changed a decision")
    return {c:(state,"|".join(sorted(set(review.record["details"][c]["reasons"]))),
               packets[c]["kind"] if c in packets else "OUTSIDE_QA")
            for c,state in states.items()}


def predict(rule_id,events):
    outputs = infer(events)
    state,why,packet = outputs.get(rule_id,("UNSUPPORTED","","OUTSIDE_QA"))
    check(state in STATES,"Invalid state")
    return dict(rule=rule_id,state=state,reason=why,packet=packet,
                covered=int(rule_id in outputs),in_qa=int(rule_id in RULES),
                decision=MATCH.get(state,"NO_DECISION"))


def join_labels(items,predictions):
    rows = []
    for i,(item,pred) in enumerate(zip(items,predictions,strict=True),1):
        label = item["ground_truth_label"]
        check(label in CLASSES and pred["rule"]==item["rule_id"],"Item mismatch")
        rows.append(dict(row=i,split=item["dataset_split"],**pred,gold=label,
                         match=int(label==pred["decision"])))
    return rows


def score(rows):
    n = len(rows)
    decided = sum(r["decision"]!="NO_DECISION" for r in rows)
    correct = sum(r["match"] for r in rows)
    counts = Counter(r["state"] for r in rows)
    # Optional sensitivity check only. This constant fallback is not a v6.5 prediction.
    fallback = sum((r["decision"] if r["decision"]!="NO_DECISION" else "BASELESS")
                   ==r["gold"] for r in rows)
    return dict(n=n,implemented=sum(r["covered"] for r in rows),
                decisions=decided,correct=correct,coverage_pct=round(100*decided/n,4),
                accuracy_when_decided_pct=round(100*correct/decided,4) if decided else "NA",
                strict_hit_pct=round(100*correct/n,4),fallback_hits=fallback,
                **{s:counts[s] for s in STATES})


def tables(rows):
    groups = {"all":rows,"core":[r for r in rows if r["covered"]],
              "outside":[r for r in rows if not r["covered"]],
              "qa":[r for r in rows if r["in_qa"]]}
    for key in ("dev","heldout_test"):
        groups[key] = [r for r in rows if r["split"]==key]
        groups["core_"+key] = [r for r in groups[key] if r["covered"]]
    metrics = [dict(group=k,**score(v)) for k,v in groups.items()]
    rules = []
    for code in sorted({r["rule"] for r in rows}):
        part = [r for r in rows if r["rule"]==code]
        rules.append(dict(rule=code,split=part[0]["split"],**score(part),
                          **{k:sum(r["gold"]==k for r in part) for k in CLASSES}))
    confusion = []
    for key,part in groups.items():
        for label in CLASSES:
            c = Counter(r["state"] for r in part if r["gold"]==label)
            confusion.append(dict(group=key,gold=label,**{s:c[s] for s in STATES}))
    return {"items":rows,"metrics":metrics,"rules":rules,"states_by_label":confusion}


def evaluate():
    data = SOURCE.read_bytes()
    check(sha256(data).hexdigest()==PIN,"Unexpected benchmark bytes")
    items = json.loads(data)
    blind = [(r["rule_id"],r["events"]) for r in items]
    check(len(blind)==300 and len({es[0][CASE] for _,es in blind})==300,"Wrong sample")
    predictions = [predict(code,events) for code,events in blind]
    rows = join_labels(items,predictions)
    check(Counter(r["gold"] for r in rows)==Counter(dict.fromkeys(CLASSES,100)),"Label balance")
    check(Counter(r["split"] for r in rows)==Counter(dev=150,heldout_test=150),"Split")
    stats = tables(rows)
    events = [e for _,seq in blind for e in seq]
    stats["input"] = [dict(file=SOURCE.name,sha256=PIN,samples=len(items),events=len(events),
                            **{k:sum(e.get(k) is not None for e in events)
                               for k in ("EventID","OfferID",LIFE)})]
    return stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    result = evaluate()
    for name,values in result.items():
        buf = io.StringIO()
        writer = csv.DictWriter(buf,fieldnames=values[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(values)
        path = DEST/(name+".csv")
        if args.verify or path.exists():
            check(path.read_text(encoding="utf8")==buf.getvalue(),"Changed "+name)
        else:
            DEST.mkdir(parents=True,exist_ok=True)
            with path.open("x",encoding="utf8",newline="\n") as out:
                out.write(buf.getvalue())
    print(result["input"])
    for m in result["metrics"]:
        print(m["group"],m["n"],m["decisions"],m["correct"],m["UNKNOWN"],
              m["INACTIVE"],m["UNSUPPORTED"],m["fallback_hits"])


if __name__=="__main__":
    main()
