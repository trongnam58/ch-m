"""Standard-library receipt audit. No network, model invocation or scoring imports."""
from collections import Counter
import csv
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from . import ROOT, SOURCE, MODEL, OUT

RUN = OUT / "run01"
RESULTS = RUN / "report"
HERE = Path(__file__).parent
EXPECTED = {"ENTAILED","CONTRADICTED","BASELESS"}


def check(value, reason):
    if not value:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def body(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()


def table(path):
    with path.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def save(path, val):
    if path.exists():
        check(path.read_bytes()==val,"Previously audited file changed")
    else:
        with path.open("xb") as f:
            f.write(val)


def main():
    spec = read(HERE/"protocol.json")
    check(digest(SOURCE.read_bytes())==spec["data_sha256"],"Different input")
    for filename, pin in read(RESULTS/"manifest.json").items():
        check(digest((ROOT/filename).read_bytes())==pin, "Changed file: "+filename)
    prompts = {x["row"]:x["payload"] for x in lines(RUN/"requests.jsonl")}
    batches = {tuple(x["rows"]):x for x in lines(RUN/"batch_requests.jsonl")}
    events = lines(OUT/"discovery.jsonl")+lines(RUN/"calls.jsonl")+lines(RUN/"batch_calls.jsonl")
    started = {x["call"]:x for x in events if x["phase"]=="start"}
    ended = [x for x in events if x["phase"]=="end"]
    check(len(events)==2*len(started)==2*len(ended),"Incomplete call journal")
    check(len({x["call"] for x in ended})==len(ended),"Duplicate end record")
    seen,ids,outputs,log = Counter(),set(),{},[]
    for e in ended:
        s=started[e["call"]]
        check(s["payload_sha256"]==e["payload_sha256"] and s["rows"]==e["rows"],"Journal mismatch")
        check(datetime.fromisoformat(s["time"]) <= datetime.fromisoformat(e["time"]),"Clock order")
        log.append(dict(started_utc=s["time"],**e))
        if e["method"]=="GET":
            check(not e["rows"],"Unexpected discovery rows")
            continue
        group=tuple(e["rows"])
        single=len(group)==1
        payload=prompts[group[0]] if single else batches[group]["payload"]
        check(digest(body(payload))==e["payload_sha256"],"Request hash mismatch")
        check(payload["model"]==MODEL,"Unexpected model")
        if e["status"]!=200:
            continue
        check(e.get("returned_model")==MODEL and e.get("response_id") and e["response_id"] not in ids,
              "Missing or reused completion id")
        ids.add(e["response_id"])
        u=e["usage"]
        check(u["total_tokens"]==u["prompt_tokens"]+u["completion_tokens"],"Token mismatch")
        try:
            result=json.loads(e["content"])
        except (KeyError,TypeError,ValueError):
            result=None
        if single:
            result={"":result}
        keys=[""] if single else ["x"+str(k) for k in range(len(group))]
        contexts=json.loads(payload["messages"][1]["content"])
        for i,k in zip(group,keys,strict=True):
            seen[i]+=1
            ctx=contexts if single else contexts[k]
            check(ctx==json.loads(prompts[i]["messages"][1]["content"]),"Mismatched slot evidence")
            answer=result[k] if isinstance(result,dict) and set(result)==set(keys) else None
            ok=(e["finish_reason"]=="stop" and isinstance(answer,dict)
                and set(answer)=={"root","concept","verdict","reason"}
                and all(isinstance(v,str) and v.strip() for v in answer.values())
                and answer["verdict"] in EXPECTED)
            graph=ctx["policy_graph"]
            valid=bool(ok and answer["root"]==graph["root"] and answer["concept"] in graph["mentions"])
            outputs[i]=(answer["verdict"] if ok else "NO_OUTPUT",valid,e["response_id"],
                        answer["reason"] if ok else "")
    check(all(n==1 for n in seen.values()),"Repeated successful call")
    saved=table(RESULTS/"items.csv")
    baseline=table(ROOT/"research/iciit2027/v69/items.csv")
    check(len(saved)==len(baseline)==300,"Row count mismatch")
    for n,(q,r,old) in enumerate(zip(read(SOURCE),saved,baseline,strict=True),1):
        obs,valid,rid,reason=outputs.get(n,("NO_OUTPUT",False,"",""))
        check(q["ground_truth_label"]==r["gold"]==old["gold"] and q["rule_id"]==r["rule"]==old["rule"]
              and str(n)==r["row"]==old["row"] and q["trace_origin"].startswith(r["origin"]+"_")
              and q["dataset_split"]==r["split"],"Paired data mismatch")
        check(obs==r["llm_graph"] and int(r["graph_citation"])==valid and rid==r["response_id"],
              "Incorrect raw answer mapping")
        check(r["model_reason"]==reason,"Changed model reason")
        accepted=obs if valid and obs==old["v69"] else "NO_OUTPUT"
        check(r["live_checked"]==accepted and r["offline"]==old["v69"],"Decision mismatch")
    real=[r for r in saved if r["origin"]=="BPIC2017_REAL"]
    check(len(real)==224 and real==table(RESULTS/"real_224.csv"),"Real subset mismatch")
    metrics=table(RESULTS/"metrics.csv")
    for group,group_rows in (("all",saved),("BPIC2017_REAL",real),
                              ("real_heldout_test",[r for r in real if r["split"]=="heldout_test"])):
        for arm in ("offline","llm_graph","live_checked"):
            item=next(m for m in metrics if m["group"]==group and m["arm"]==arm)
            correct=sum(r["gold"]==r[arm] for r in group_rows)
            fs=[]
            for label in EXPECTED:
                tp=sum(r["gold"]==label==r[arm] for r in group_rows)
                den=sum((r["gold"]==label)+(r[arm]==label) for r in group_rows)
                fs.append(2*tp/den if den else 0)
            check(correct==int(item["correct"]) and abs(sum(fs)/3-float(item["macro_f1"]))<1e-6,
                  "Independent scoring mismatch")
    evidence=b"".join(body(item)+b"\n" for item in log)
    check(b"csk-" not in evidence and b"Bearer " not in evidence,"Unexpected key")
    save(RESULTS/"api_calls.jsonl",evidence)
    report=dict(rows_checked=len(saved),real_rows=len(real),unique_completion_ids=len(ids),
                rows_with_http_200=len(outputs),attempts_including_logged_model_discovery=len(ended),
                journal_sha256=digest(evidence),metrics_checked=["all","BPIC2017_REAL","real_heldout_test"],
                checked_against=spec["offline_commit"])
    save(RESULTS/"audit.json",body(report)+b"\n")
    print(report)


if __name__=="__main__":
    main()
