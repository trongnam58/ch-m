"""Obtain v6.3 proposals once for each public utterance. Gold is never loaded here."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys

from v5.graph import ROOT, key
from v60.language import MODEL
from v60.run import write
from v61.language import request
from v63.engine import INTENTS, digest, questions
from v63.live import CLASSIFIER, sanitize, schema
from v63.planner import batches, prepare, decode

HERE = Path(__file__).resolve().parent
OUT = ROOT/"results/loan/workflow_v64"
DEST = ROOT/"research/iciit2027/v64"
OLD = DEST.parent/"v63"


def texts(topic):
    return questions(HERE/("cases.txt" if topic=="case" else "questions.txt"))


def prompts(topic):
    data = texts(topic)
    if topic=="case":
        ordered = sorted(data,key=lambda i:key("case64",data[i]))
        groups = [{f"u{j}":i for j,i in enumerate(ordered[k:k+8])}
                  for k in range(0,len(ordered),8)]
    else:
        groups = batches(data)
    for ids in groups:
        batch = {k:data[q] for k,q in ids.items()}
        if topic=="case":
            msg = [dict(role="system",content=CLASSIFIER),
                   dict(role="user",content=json.dumps(batch,ensure_ascii=False,separators=(",",":")))]
            fmt = schema(ids,{"intent":INTENTS})
        else:
            msg,fmt = prepare(batch)
        yield ids,batch,msg,fmt


def run(topic,folder,client=None,token=None):
    folder.mkdir(parents=True,exist_ok=True)
    saved = dict(model=MODEL,calls=[],entries={})
    for j,(ids,batch,msg,fmt) in enumerate(prompts(topic)):
        pin = key(MODEL,msg,fmt)
        path = folder/f"{topic}_{j}.json"
        if not path.exists():
            if client is None:
                raise ValueError("Missing cache "+path.name)
            obj,usage = request(client,token,msg,fmt)
            if type(obj)!=dict or set(obj)!=set(ids):
                obj = {}
            entries = {q:(sanitize("case",obj.get(k)) if topic=="case"
                          else decode(batch[k],obj.get(k))) for k,q in ids.items()}
            write(path,dict(pin=pin,entries=entries,usage=usage))
        record = json.loads(path.read_bytes())
        if pin!=record["pin"] or set(record["entries"])!=set(ids.values()):
            raise ValueError("Stale prediction")
        saved["entries"].update(record["entries"])
        saved["calls"].append(dict(pin=pin,**record["usage"]))
        print(topic,j,len(ids),flush=True)
    check(topic,saved)
    path = folder/(topic+".json")
    if not path.exists():
        write(path,saved)
    elif saved!=json.loads(path.read_bytes()):
        raise ValueError("Cache drift")
    return saved


def check(topic,saved):
    pins = [key(MODEL,msg,fmt) for _,_,msg,fmt in prompts(topic)]
    if (saved["model"]!=MODEL or [c["pin"] for c in saved["calls"]]!=pins
            or set(texts(topic))!=set(saved["entries"])):
        raise ValueError("Changed prompts or coverage")
    for obj in saved["entries"].values():
        if obj!=sanitize("case" if topic=="case" else "parse",obj):
            raise ValueError("Malformed prediction")
    return saved["entries"]


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--topic",choices=["case","policy","all"],default="all")
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("--interactive",action="store_true")
    args = parser.parse_args()
    topics = ("case","policy") if args.topic=="all" else (args.topic,)
    if args.offline:
        for name in topics:
            run(name,args.out/"live")
    else:
        import httpx
        if args.interactive and not sys.stdin.isatty():
            raise ValueError("Interactive terminal required")
        secret = (getpass.getpass("Cerebras key (hidden): ") if args.interactive
                  else os.environ.get("CEREBRAS_API_KEY","")).strip()
        if not secret:
            raise ValueError("Set CEREBRAS_API_KEY or --interactive")
        with httpx.Client(timeout=65,follow_redirects=False) as connection:
            for name in topics:
                run(name,args.out/"live",connection,secret)
