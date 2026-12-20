"""Independent row-level verification using only the Python standard library.

No transport, classifier, generator, scoring function or model is imported here.
"""
from collections import Counter
import json
from v69_live.audit import check, lines, table, digest, body, save, read
from . import ROOT, SOURCE, PACKETS, SPEC, JOURNAL, REPORT, OLD, MODEL

LABELS={"ENTAILED","CONTRADICTED","BASELESS"}
REAL="BPIC2017_REAL"
NO="NO_OUTPUT"


def fact_from_input(c):
    """Recompute claims by navigating each trigger rather than using the production sets."""
    if "required_clause_facts" in c:
        for req in c["required_clause_facts"].values():
            if req["matching_activity_count"]>0 or len(req["populated_fields"])>0:
                return "HAS_DIRECT_FACT"
        return "NO_DIRECT_FACT"
    rel=c["relation"]
    left,right=c["A_observations"],c["B_observations"]
    yes=[p for p,state in left if state=="TRUE"]
    unknown=[p for p,state in left if state=="OPEN"]
    def linked(p,q):
        if p>=q:
            return False
        if c.get("max_days") and [p,q] not in c["within_deadline_ordered_pairs"]:
            return False
        if "Chain" in rel and [p,q] not in c["adjacent_ordered_pairs"]:
            return False
        return True
    if rel=="Existence":
        if yes:
            return "PASS_EXISTS"
        return "UNKNOWN_VALUE" if unknown else "NO_PASS"
    if rel=="Not Co-Existence":
        return "BOTH_PRESENT" if left and right else "NOT_BOTH"
    if rel in ("Not Response","Not Precedence"):
        return "HAS_LINK" if any(linked(p,q) for p in yes for q in right) else "NO_LINK"
    if rel in ("Precedence","Chain Precedence"):
        if not right:
            return "NO_B"
        unsure=False
        for q in right:
            if any(linked(p,q) for p in yes):
                continue
            if not any(linked(p,q) for p in unknown):
                return "B_WITHOUT_LINK"
            unsure=True
        return "UNKNOWN_VALUE" if unsure else "ALL_B_LINKED"
    check(rel in ("Response","Chain Response"),"Unknown activity relation")
    if not left and c.get("condition_on_A"):
        return "MISSING_SOURCE"
    for p in yes:
        if not any(linked(p,q) for q in right):
            return "A_WITHOUT_LINK"
    for p in unknown:
        if not any(linked(p,q) for q in right):
            return "UNKNOWN_VALUE"
    return "ALL_ENABLED_LINKED" if yes else "NO_ENABLED_A"


def json_output(entry):
    try:
        return json.loads(entry["content"]) if entry.get("finish_reason")=="stop" else None
    except (ValueError,KeyError,TypeError):
        return None


def main():
    spec=read(SPEC)
    for name,pin in {**spec["frozen_files"],**read(REPORT/"manifest.json")}.items():
        check(digest((ROOT/name).read_bytes())==pin,"Changed asset: "+name)
    for path,field in ((SOURCE,"source_sha256"),(PACKETS,"requests_sha256"),
                       (OLD/"items.csv","old_items_sha256"),(OLD/"api_calls.jsonl","old_journal_sha256")):
        check(digest(path.read_bytes())==spec[field],"Protocol input changed: "+field)
    original=OLD.parent/"requests.jsonl"
    check(digest(original.read_bytes())==read(ROOT/"v69_live/protocol.json")["request_file_sha256_lf"],
          "Original per-item requests differ")
    previous={x["row"]:json.loads(x["payload"]["messages"][1]["content"]) for x in lines(original)}
    oldcalls=[e for e in lines(OLD/"api_calls.jsonl") if e["method"]=="POST" and e["status"]==200]
    old=table(OLD/"items.csv")
    data=read(SOURCE)
    current=table(REPORT/"items.csv")
    real=[r for r in current if r["origin"]==REAL]
    check(len(real)==224 and real==table(REPORT/"real_224.csv"),"Incorrect real subset")
    check(len(data)==len(old)==len(current)==len(previous)==300,"Wrong row count")
    eventlog=lines(JOURNAL)
    begins={s["call"]:s for s in eventlog if s["phase"]=="start"}
    ends=[e for e in eventlog if e["phase"]=="end"]
    check(len(eventlog)==2*len(begins)==2*len(ends)==2*len({e["call"] for e in ends}),"Orphan request")
    check(lines(REPORT/"api_calls.jsonl")==[dict(started_utc=begins[e["call"]]["time"],**e) for e in ends],
          "Consolidated journal does not match")
    by_group={tuple(g["rows"]):g for g in lines(PACKETS)}
    ok=[e for e in ends if e["method"]=="POST" and e["status"]==200]
    check([c["rows"] for c in oldcalls]==[c["rows"] for c in ok],"Old/new group layout mismatch")
    check(len({e["response_id"] for e in ok})==len(ok)==len(by_group)==42,"Response ID coverage")
    check(not {e["response_id"] for e in ok}.intersection(e["response_id"] for e in oldcalls),
          "Reused baseline completion ID")
    for e in ends:
        check(all(e[k]==v for k,v in begins[e["call"]].items() if k not in ("phase","time")),"Receipt mismatch")
        if e["method"]=="GET":
            check(not e["rows"],"Discovery unexpectedly contains cases")
        else:
            g=by_group[tuple(e["rows"])]
            check(e["payload_sha256"]==digest(body(g["payload"]))==g["sha256"],"Payload digest")
    seen=Counter()
    for e,prior in zip(ok,oldcalls,strict=True):
        check(e["returned_model"]==MODEL==prior["returned_model"],"Model changed")
        g=by_group[tuple(e["rows"])]
        p=g["payload"]
        in_json=json.loads(p["messages"][1]["content"])
        schema=p["response_format"]["json_schema"]["schema"]
        out=json_output(e)
        was=json_output(prior)
        single=len(e["rows"])==1
        keys=[""] if single else ["x"+str(i) for i in range(len(e["rows"]))]
        for key,n in zip(keys,e["rows"],strict=True):
            seen[n]+=1
            check(g["slots"][key]==n,"Unexpected slot")
            ctx=in_json if single else in_json[key]
            check(ctx==previous[n],"Facts differ from baseline")
            graph=ctx["policy_graph"]
            f=(schema if single else schema["properties"][key])["properties"]
            check(f["root"]["enum"]==[graph["root"]] and f["concept"]["enum"]==graph["mentions"]
                  and set(f["verdict"]["enum"])==LABELS and len(f["fact"]["enum"])>=2,"Schema mismatch")
            item=out if single else out[key] if isinstance(out,dict) and set(keys)==set(out) else None
            olditem=was if single else was[key]
            m,r,q=old[n-1],current[n-1],data[n-1]
            check(str(n)==m["row"]==r["row"] and q["ground_truth_label"]==m["gold"]==r["gold"]
                  and q["dataset_split"]==m["split"]==r["split"]
                  and q["trace_origin"].startswith(r["origin"]+"_") and m["origin"]==r["origin"]
                  and q["rule_id"]==m["rule"]==r["rule"],"Data alignment")
            check(r["slot"]==key and e["response_id"]==r["response_id"] and r["call"]==e["call"],
                  "New response attribution error")
            old_cite=olditem["root"]==graph["root"] and olditem["concept"] in graph["mentions"]
            check(prior["response_id"]==r["v69_response_id"]==m["response_id"]
                  and olditem["verdict"]==r["v69_raw"]==m["llm_graph"]
                  and int(r["v69_citation"])==old_cite and r["offline"]==m["offline"]
                  and m["live_checked"]==r["v69_checked"],"Baseline prediction changed")
            valid=(isinstance(item,dict) and set(item)=={"root","concept","verdict","fact","reason"}
                   and all(isinstance(v,str) and v.strip() for v in item.values()) and item["verdict"] in LABELS)
            raw=item["verdict"] if valid else NO
            citation=bool(valid and item["root"]==graph["root"] and item["concept"] in graph["mentions"])
            expected=fact_from_input(ctx["case_control"])
            factual=bool(valid and item["fact"]==expected)
            accepted=raw if citation and raw==m["offline"] else NO
            grounded=accepted if factual else NO
            check(raw==r["raw"] and int(r["citation"])==citation and int(r["fact_ok"])==factual
                  and r["expected_fact"]==expected and r["checked"]==accepted and r["grounded"]==grounded,
                  "Changed gate decision")
            for k,v in (("reason","model_reason"),("concept","cited_concept"),("fact","model_fact"),("root","cited_root")):
                check((item[k] if valid else "")==r[v],"Model content changed")
    check(seen==Counter(range(1,301)),"Missing or repeated cases")
    metrics=table(REPORT/"metrics.csv")
    for name,group in (("all",current),(REAL,real),("real_heldout_test",[r for r in real if r["split"]=="heldout_test"])):
        for arm in ("offline","v69_raw","v69_checked","raw","checked","grounded"):
            row=next(m for m in metrics if m["group"]==name and m["arm"]==arm)
            correct=sum(x[arm]==x["gold"] for x in group)
            f1=0
            for label in LABELS:
                tp=sum(x[arm]==x["gold"]==label for x in group)
                den=sum((x[arm]==label)+(x["gold"]==label) for x in group)
                f1+=2*tp/den
            check(correct==int(row["correct"]) and abs(f1/3-float(row["macro_f1"]))<1e-6
                  and abs(100*correct/len(group)-float(row["accuracy"]))<1e-5,"Metric mismatch")
    used=read(REPORT/"usage.json")
    check(used["total_tokens"]==sum(e["usage"]["total_tokens"] for e in ok),"Usage mismatch")
    result=dict(rows=len(seen),real=len(real),exact_paired_inputs=len(seen),attempts_including_discovery=len(ends),
                completion_ids=len(ok),unique_request_ids=len({e["headers"].get("x-request-id") for e in ok}
                -{None,""}),independent_metric_checks=18,protocol_sha256=digest(SPEC.read_bytes()),
                original_journal_sha256=digest(JOURNAL.read_bytes()),report_manifest_sha256=digest((REPORT/"manifest.json").read_bytes()))
    save(REPORT/"audit.json",body(result)+b"\n")
    print("Independent audit:",result)


if __name__=="__main__":
    main()
