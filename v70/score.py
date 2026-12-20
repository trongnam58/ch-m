"""Offline replay of the frozen v7.0 protocol, joined to gold only after inference."""
from collections import Counter,defaultdict
import json
from statistics import median
import sys

from v5.graph import CASE, identifier
from v60.policy import Grant
from v66.bounds import GAP, SKIP
from v66.run import score, as_csv
from v69.policy import classify
from v69.service import summary as viewer_summary
from v69_live.audit import table
from v69_live.compare import REFERENCE, SOURCE_URL, DETAIL, PAPER
from v69_live.run import inputs, records
from v69_live.score import no_network
from v69_live.transport import encode, sha
from . import ROOT, SOURCE, REPORT, OLD, JOURNAL, PACKETS, SPEC
from .core import decisions, parse, project
from .receipts import map_calls, call_table
from .run import prepare, save, check, OLD_ITEMS, OLD_LOG

ARMS=("offline","v69_raw","v69_checked","raw","checked","grounded")
REAL="BPIC2017_REAL"
ORIGINS=(REAL,"SEMANTIC_FAULT_INJECTION","SYNTHETIC")


def join(rows):
    check(sha((OLD/"items.csv").read_bytes())==OLD_ITEMS,"Baseline changed")
    check(sha((OLD/"api_calls.jsonl").read_bytes())==OLD_LOG,"Old API journal changed")
    old=table(OLD/"items.csv")
    data=json.loads(SOURCE.read_bytes())
    for n,(pred,q,r) in enumerate(zip(rows,data,old,strict=True),1):
        origin=next(o for o in ORIGINS if q["trace_origin"].startswith(o+"_"))
        key=(str(n),pred["rule"],pred["root"],q["dataset_split"],origin,q["ground_truth_label"],
             pred["offline"],pred["slot"],pred["strict_offline"])
        check(key==tuple(r[k] for k in ("row","rule","root","split","origin","gold","offline","slot","strict_offline")),
              "Old/new alignment failed")
        pred.update(origin=origin,split=q["dataset_split"],gold=q["ground_truth_label"],
                    v69_raw=r["llm_graph"],v69_checked=r["live_checked"],
                    v69_citation=int(r["graph_citation"]),v69_response_id=r["response_id"])
    check([sum(x["origin"]==o for x in rows) for o in ORIGINS]==[224,60,16],"Wrong subgroups")


def evaluate():
    groups=prepare(verify=True)
    answers,log=map_calls(groups,records(JOURNAL))
    outcomes,evidence=[],[]
    for i,triple in enumerate(inputs(),1):
        events,code,chunk=triple
        ctx=project(triple)
        graph=ctx["policy_graph"]
        call,rid,slot,obj=answers[i]
        local=classify(events,code,chunk["text"])
        d=decisions(ctx,obj,local.prediction)
        out=obj if parse(obj) else {}
        proof=local.strict.label if local.strict.label!=GAP else "UNRESOLVED"
        ids=frozenset(filter(None,(identifier(e.get("EventID")) for e in events)))
        grant=Grant(events[0].get(CASE),"auditor","audit",True,False,False,ids)
        viewer=viewer_summary(events,grant,code,chunk["text"])["kind"]
        row=dict(row=i,rule=code,call=call,response_id=rid,slot=slot,root=graph["root"],
                 allowed_concepts=" | ".join(graph["mentions"]),cited_root=out.get("root",""),
                 cited_concept=out.get("concept",""),model_fact=out.get("fact",""),
                 offline=local.prediction,**d,strict_offline=proof,
                 strict_live=d["grounded"] if d["grounded"]==proof else "UNRESOLVED",
                 viewer_result=viewer,model_reason=out.get("reason",""),
                 context_sha256=sha(encode(ctx).encode()))
        outcomes.append(row)
        evidence.append(dict(row=i,call=call,response_id=rid,slot=slot,graph=graph,
                             observation=ctx["case_control"],model_output=obj,
                             expected_fact=d["expected_fact"],graph_valid=d["citation"],
                             fact_valid=d["fact_ok"],decision=d["grounded"]))
    join(outcomes)
    return outcomes,log,evidence


def partitions(rows):
    groups={"all":rows}
    groups.update({o:[x for x in rows if x["origin"]==o] for o in ORIGINS})
    groups["other_76"]=[x for x in rows if x["origin"]!=REAL]
    for tag in ("dev","heldout_test"):
        p=[x for x in rows if x["split"]==tag]
        groups[tag]=p
        groups["real_"+tag]=[x for x in p if x["origin"]==REAL]
    for tag,choose in (("core",lambda r:int(r["rule"][1:])<=22),
                       ("other_rules",lambda r:int(r["rule"][1:])>22),
                       ("single",lambda r:not r["slot"]),("batched",lambda r:bool(r["slot"]))):
        groups[tag]=[x for x in rows if choose(x)]
    return groups


def paired(rows,name):
    changes={}
    for tag,prev,curr in [("raw","v69_raw","raw"),("checked","v69_checked","checked"),
                          ("grounded_vs_old_gate","v69_checked","grounded")]:
        a=[r[prev]==r["gold"] for r in rows]
        b=[r[curr]==r["gold"] for r in rows]
        changes[tag+"_gained"]=sum(y and not x for x,y in zip(a,b))
        changes[tag+"_lost"]=sum(x and not y for x,y in zip(a,b))
    return dict(group=name,n=len(rows),
                citations_v69=sum(r["v69_citation"] for r in rows),
                citations_v70=sum(r["citation"] for r in rows),
                correct_root=sum(r["root_ok"] for r in rows),
                correct_concept=sum(r["concept_ok"] for r in rows),
                correct_fact=sum(r["fact_ok"] for r in rows),
                both_graph_and_fact=sum(r["citation"] and r["fact_ok"] for r in rows),
                **{arm:sum(r[arm]==r["gold"] for r in rows) for arm in ARMS},
                abstained=sum(r["grounded"]==SKIP for r in rows),
                strict_offline=sum(r["strict_offline"]!="UNRESOLVED" for r in rows),
                strict_live=sum(r["strict_live"]!="UNRESOLVED" for r in rows),**changes)


def diagnostics(rows):
    """Describe choice concentration and fact errors. Never modify any decision."""
    concepts,facts=[],[]
    for name in sorted({r["root"] for r in rows}):
        group=[r for r in rows if r["root"]==name]
        terms=group[0]["allowed_concepts"].split(" | ")
        check(all(r["allowed_concepts"]==group[0]["allowed_concepts"] for r in group),
              "Direct graph differs for the same root")
        used=Counter(r["cited_concept"] for r in group if r["citation"])
        concepts.append(dict(root=name,n=len(group),choices=len(terms),selected=len(used),
                             valid=sum(used.values()),first_term=terms[0],chose_first=used[terms[0]],
                             allowed=group[0]["allowed_concepts"],counts=encode(used)))
    for fact in sorted({r["expected_fact"] for r in rows}):
        group=[r for r in rows if r["expected_fact"]==fact]
        facts.append(dict(expected_fact=fact,n=len(group),real=sum(r["origin"]==REAL for r in group),
                          fact_correct=sum(r["fact_ok"] for r in group),
                          raw_correct=sum(r["raw"]==r["gold"] for r in group),
                          accepted=sum(r["grounded"]!=SKIP for r in group),
                          model_choices=encode(Counter(r["model_fact"] for r in group))))
    return concepts,facts


def reports(rows,log,evidence):
    metrics,classes,comparison,summary=[],[],[],[]
    groups=partitions(rows)
    for tag,part in groups.items():
        summary.append(paired(part,tag))
        for arm in ARMS:
            m,cl=score(part,arm)
            metrics.append(dict(group=tag,arm=arm,**m))
            classes.extend(dict(group=tag,arm=arm,**c) for c in cl)
            if tag not in REFERENCE:
                continue
            n,acc,f1,field=REFERENCE[tag]
            count,=[i for i in range(n+1) if round(100*i/n,2)==acc]
            check(m["n"]==n,"Reference population mismatch")
            comparison.append(dict(group=tag,arm=arm,n=n,correct=m["correct"],accuracy=m["accuracy"],
                macro_f1=m["macro_f1"],no_output=m["no_output"],mde_inferred_correct=count,
                mde_published_acc=acc,mde_published_f1=f1,delta_correct=m["correct"]-count,
                delta_pp=round(100*(m["correct"]-count)/n,5),mde_field=field,
                url=SOURCE_URL+(PAPER if tag=="dev" else DETAIL)))
    rules=[paired([r for r in rows if r["rule"]==c],c) for c in sorted({r["rule"] for r in rows})]
    calls=call_table(log)
    posts=[c for c in calls if c["method"]=="POST"]
    repeats=defaultdict(list)
    for r in rows:
        repeats[r["context_sha256"]].append(r)
    duplicates=[dict(context_sha256=key,n=len(group),rows=" ".join(str(x["row"]) for x in group),
                     **{a:len({r[a] for r in group}) for a in ("gold","v69_raw","raw","grounded")})
                for key,group in repeats.items() if len(group)>1]
    usage=dict(start=posts[0]["started_utc"],end=posts[-1]["ended_utc"],api_attempts=len(log),
               posts=len(posts),status=Counter(str(c["http_status"]) for c in posts),
               slots=Counter(str(c["key_slot"]) for c in calls),
               unique_responses=len({c["response_id"] for c in posts if c["response_id"]}),
               rows=len(rows),finishes=Counter(c["finish"] for c in posts),
               checks=Counter(r["check"] for r in rows),viewer=Counter(r["viewer_result"] for r in rows),
               distinct_contexts=len(repeats),repeated_groups=len(duplicates),
               inconsistent_raw_groups=sum(d["raw"]>1 for d in duplicates),
               inconsistent_old_groups=sum(d["v69_raw"]>1 for d in duplicates),
               median_ms=median(c["elapsed_ms"] for c in posts),
               **{k:sum(int(c[k] or 0) for c in posts) for k in ("total_tokens","prompt_tokens","completion_tokens")})
    concepts,facts=diagnostics(rows)
    tables=dict(items=rows,real_224=groups[REAL],metrics=metrics,classes=classes,summary=summary,
                concepts=concepts,facts=facts,
                comparison=comparison,rules=rules,calls=calls,repeats=duplicates,
                raw_errors=[r for r in rows if r["raw"]!=r["gold"]],
                issues=[r for r in rows if r["check"]!="accepted" or r["raw"]!=r["gold"]],
                changed=[r for r in rows if r["raw"]!=r["v69_raw"]])
    files={k+".csv":(as_csv(v) if v else as_csv(rows[:1]).splitlines()[0]+"\n").encode()
           for k,v in tables.items()}
    for key,items in (("api_calls",log),("evidence",evidence)):
        files[key+".jsonl"]=b"".join(encode(x).encode()+b"\n" for x in items)
    files["usage.json"]=(json.dumps(usage,sort_keys=True,indent=2)+"\n").encode()
    return files,summary,usage


def main():
    sys.addaudithook(no_network)
    files,summary,usage=reports(*evaluate())
    verify="--verify" in sys.argv
    if not verify:
        REPORT.mkdir(exist_ok=True)
    for name,data in files.items():
        check(b"csk-" not in data and b"Bearer " not in data,"Potential credential")
        save(REPORT/name,data,verify)
    assets=[SPEC,PACKETS,JOURNAL,OLD/"items.csv",OLD/"api_calls.jsonl",
            *(REPORT/f for f in files),*(ROOT/"v70").glob("*.py")]
    pins={f.relative_to(ROOT).as_posix():sha(f.read_bytes()) for f in assets}
    save(REPORT/"manifest.json",(encode(pins)+"\n").encode(),verify)
    print(encode(usage))
    for q in summary:
        if q["group"] in ("all",REAL,"real_heldout_test"):
            print(encode(q))


if __name__=="__main__":
    main()
