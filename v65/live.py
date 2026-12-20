"""Send only the public D templates, once. The same proposals drive both arms."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys

from v5.graph import key
from v60.language import MODEL
from v60.run import write
from v61.language import request
from v63.engine import INTENTS, questions
from v63.live import CLASSIFIER, sanitize, schema
from . import HERE, OUT


def bank():
    return questions(HERE/"cases.txt")


def batches():
    texts = bank()
    ids = sorted(texts,key=lambda q:key("case65",texts[q]))
    for n in range(0,len(ids),8):
        section = {f"u{i}":q for i,q in enumerate(ids[n:n+8])}
        data = {k:texts[q] for k,q in section.items()}
        msgs = [dict(role="system",content=CLASSIFIER),
                dict(role="user",content=json.dumps(data,ensure_ascii=False,separators=(",",":")))]
        fmt = schema(section,{"intent":INTENTS})
        yield section,msgs,fmt,key(MODEL,msgs,fmt)


def check(saved):
    if (saved["model"]!=MODEL or set(saved["entries"])!=set(bank())
            or [b["pin"] for b in saved["calls"]]!=[b[-1] for b in batches()]
            or any(sanitize("case",v)!=v for v in saved["entries"].values())):
        raise ValueError("Question, model or output drift")
    return saved["entries"]


def run(out,client=None,token=None):
    out.mkdir(exist_ok=True,parents=True)
    results = dict(model=MODEL,entries={},calls=[])
    for n,(section,msgs,fmt,pin) in enumerate(batches()):
        path = out/f"batch_{n}.json"
        if not path.exists():
            if client is None:
                raise ValueError("Missing batch")
            obj,usage = request(client,token,msgs,fmt)
            if type(obj)!=dict or set(obj)!=set(section):
                obj = {}
            write(path,dict(pin=pin,entries={q:sanitize("case",obj.get(k))
                                            for k,q in section.items()},usage=usage))
        record = json.loads(path.read_bytes())
        if record["pin"]!=pin or set(record["entries"])!=set(section.values()):
            raise ValueError("Changed prompt")
        results["entries"].update(record["entries"])
        results["calls"].append(dict(pin=pin,**record["usage"]))
        print("batch",n,len(section),flush=True)
    check(results)
    path = out/"case.json"
    if not path.exists():
        write(path,results)
    elif json.loads(path.read_bytes())!=results:
        raise ValueError("Changed results")


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--interactive",action="store_true")
    p.add_argument("--offline",action="store_true")
    args = p.parse_args()
    if args.offline:
        run(args.out)
    else:
        import httpx
        if args.interactive and not sys.stdin.isatty():
            raise ValueError("TTY required")
        token = (getpass.getpass("Cerebras key (hidden): ") if args.interactive
                 else os.environ.get("CEREBRAS_API_KEY","")).strip()
        if not token:
            raise ValueError("Provide CEREBRAS_API_KEY or --interactive")
        with httpx.Client(timeout=65,follow_redirects=False) as client:
            run(args.out,client,token)
