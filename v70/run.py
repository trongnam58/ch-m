"""Freeze the full run before requesting credentials. Only --live can issue a request."""
import argparse
import sys
import time
from pathlib import Path
from v69_live.run import inputs, PIN, records
from v69_live.transport import credentials, encode, request, session, sha, utc
from . import ROOT, RUN, SPEC, PACKETS, JOURNAL, MODEL, SOURCE
from .core import build

OLD_ITEMS = "a77a07357dc236ba5a2f4b37eb66548f7214006e952ac5f18368fe21fef87a5b"
OLD_LOG = "c490be493c45a47b238a7b971f8afe1090ebf77aaad41d0ffa8ab3306c60c424"


def check(x, msg):
    if not x:
        raise ValueError(msg)


def save(path, data, verify=False):
    if path.exists() or verify:
        check(path.read_bytes()==data, "Changed file: "+str(path.name))
    else:
        with path.open("xb") as f:
            f.write(data)


def restrict(event, args):
    if event!="open" or not isinstance(args[0],str):
        return
    path=Path(args[0]).resolve()
    if ROOT/"research" in path.parents or path.suffix.lower() in (".xes",".parquet",".csv"):
        raise RuntimeError("Unrelated input")
    if ROOT/"data" in path.parents and path not in (SOURCE,ROOT/"data/processed/loan_policy_2008_48.json"):
        raise RuntimeError("Extra dataset")
    if ROOT/"results/loan/v69_live" in path.parents:
        raise RuntimeError("Previous outputs forbidden during generation")


def prepare(verify=False):
    groups=build(inputs())
    check(len(groups)==42 and sorted(i for g in groups for i in g["rows"])==list(range(1,301)),"Bad coverage")
    data=b"".join(encode(g).encode()+b"\n" for g in groups)
    check(not any(k in data for k in (b"ground_truth",b"dataset_split",b"benchmark_id",b"trace_origin",
             b"case:concept:name",b"csk-",b"time:timestamp",b"rule_id",b"offline")),"Disallowed field")
    files=["v70/core.py","v70/run.py","v70/__init__.py","v69_live/graph.py","v69_live/transport.py",
           "v69_live/run.py","v69/policy.py","data/processed/loan_policy_2008_48.json"]
    spec=dict(model=MODEL,source_sha256=PIN,rows=300,events=11628,original_commit="1eef680be27a0d5f2048708816fcc25739679a09",
              old_items_sha256=OLD_ITEMS,old_journal_sha256=OLD_LOG,requests_sha256=sha(data),
              frozen_files={f:sha((ROOT/f).read_bytes()) for f in files},
              allocation="v69_live order and slots. Seed 690300, 5 singles then 36 groups of 8 and 1 group of 7.",
              api="First HTTP 200 per group, including malformed or truncated results. Retry only transient errors. No imputation.",
              primary="Graph citation: exact root and direct concept as in v6.9. Root and allowed concepts constrained at generation.",
              accuracy="Raw verdict, v6.9-equivalent gate (citation + local agreement), and stricter v7 gate (+ exact local fact). NO_OUTPUT counted wrong.",
              fact="Closed set per template independent of observed values. Compare selected factual claim against a local calculation. Not prose entailment.",
              evaluation="Post-inference join only. All 300 and 224 REAL, heldout, other origins. Descriptive retrospective. Reference MDE aggregates only.")
    if not verify:
        RUN.mkdir(parents=True,exist_ok=True)
    save(PACKETS,data,verify)
    save(SPEC,encode(spec).encode()+b"\n",verify)
    return groups


def live(groups,slot):
    history=records(JOURNAL)
    check({e["call"] for e in history if e["phase"]=="start"}==
          {e["call"] for e in history if e["phase"]=="end"},"Unfinished attempt: inspect before resuming")
    done={tuple(e["rows"]) for e in history if e["phase"]=="end" and e["method"]=="POST" and e["status"]==200}
    remaining=[g for g in groups if tuple(g["rows"]) not in done]
    if not remaining:
        print("All groups already completed. No API call.")
        return
    secret=credentials()[0]
    with session() as client:
        def send(g=None):
            rows=g["rows"] if g else []
            body=g["payload"] if g else None
            prior=sum(e["rows"]==rows and e["phase"]=="start" for e in history)
            for retry in range(4):
                t=time.monotonic()
                meta,_=request(client,secret,slot,JOURNAL,body,rows,trial=1+prior+retry)
                status=meta["status"]
                print("group",len(done)+1 if g else "discovery","http",status,
                      meta.get("finish_reason",""),meta.get("response_id",""),meta.get("exception",""),
                      meta.get("error_code",""),(meta.get("usage") or {}).get("total_tokens"),flush=True)
                if status==200:
                    return meta,t
                if status not in (None,408,429,500,502,503,504) or retry==3:
                    raise SystemExit("Paused after HTTP failure. Inspect the journal.")
                wait=meta.get("headers",{}).get("retry-after","")
                wait=float(wait) if wait.replace(".","",1).isdigit() else 18*(retry+1)
                if wait>180:
                    raise SystemExit("Long limit. Inspect before resume.")
                time.sleep(max(wait+1,13))
        meta,_=send()
        check(MODEL in meta.get("models",[]),"Model unavailable")
        for g in remaining:
            _,t=send(g)
            done.add(tuple(g["rows"]))
            if len(done)<len(groups):
                time.sleep(max(0,12.6-(time.monotonic()-t)))
    print("Done",len(done),utc(),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--slot",type=int,default=1,choices=range(1,6))
    args=parser.parse_args()
    sys.addaudithook(restrict)
    groups=prepare(verify=args.live)
    print("Frozen 300 rows /",len(groups),"groups",sha(PACKETS.read_bytes()),flush=True)
    if args.live:
        live(groups,args.slot)
