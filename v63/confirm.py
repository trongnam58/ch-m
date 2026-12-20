"""Lock the second planner before testing new utterances. Run raw reader on matched rows."""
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
from v62.questions import row
from v62.qa import MASKS
from .engine import HERE,OUT,Plan,questions,roots,digest,fetch
from .live import READER,schema,sanitize
from .planner import run as compile_plans


def packet(batch,plans,arm):
    data = {}
    for k,(i,text) in batch.items():
        ids = fetch(text,Plan.parse(text,plans[i]),arm)
        data[k] = dict(text=text,starts=roots(text),rows={str(j):row(a) for j,a in enumerate(ids,1)})
    return [dict(role="system",content=READER),
            dict(role="user",content=json.dumps(data,ensure_ascii=False,separators=(",",":")))],schema(
                data,dict(answer=None,cite=MASKS))


def run(home,client=None,token=None):
    plans = compile_plans(home,client,token)["plans"]
    folder = home/"matched"
    folder.mkdir(parents=True,exist_ok=True)
    saved = dict(model=MODEL,calls=[],entries={"graph":{},"lookup":{}},
                 code={n:digest(HERE/n) for n in ("planner.py","confirm.py","live.py","engine.py")})
    for topic in ("blind","vi"):
        texts = questions(topic+".txt")
        order = sorted(texts,key=lambda i:key("v63-blind",texts[i]))
        for b in range(0,len(order),8):
            batch = {f"u{k}":(i,texts[i]) for k,i in enumerate(order[b:b+8])}
            for arm in (("lookup","graph") if b%16==0 else ("graph","lookup")):
                if arm=="lookup" and topic=="vi":
                    # Lookup retrieval ignores plans. Reuse first run for these utterances.
                    continue
                msgs,fmt = packet(batch,plans,arm)
                pin = key(MODEL,msgs,fmt)
                path = folder/f"{topic}_{arm}_{b}.json"
                if not path.exists():
                    if client is None:
                        raise ValueError("Missing batch")
                    obj,usage = request(client,token,msgs,fmt)
                    if type(obj)!=dict or set(obj)!=set(batch):
                        obj = {}
                    entries = {i:sanitize(arm,obj.get(k)) for k,(i,_) in batch.items()}
                    write(path,dict(entries=entries,pin=pin,usage=usage))
                record = json.loads(path.read_bytes())
                if record["pin"]!=pin or set(record["entries"])!={i for i,t in batch.values()}:
                    raise ValueError("Different inputs")
                saved["calls"].append(dict(topic=topic,arm=arm,batch=b,pin=pin,**record["usage"]))
                saved["entries"][arm].update(record["entries"])
                print(topic,arm,b,flush=True)
    path = folder/"reader.json"
    if not path.exists():
        write(path,saved)
    elif saved!=json.loads(path.read_bytes()):
        raise ValueError("Summary drift")
    return saved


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
        if args.interactive:
            if not sys.stdin.isatty():
                raise ValueError("Interactive terminal required")
            token = getpass.getpass("Cerebras key (hidden): ").strip()
        else:
            token = os.environ.get("CEREBRAS_API_KEY","").strip()
        if not token:
            raise ValueError("Set CEREBRAS_API_KEY or --interactive required")
        with httpx.Client(timeout=65,follow_redirects=False) as client:
            run(args.out,client,token)
