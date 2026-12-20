"""Public-only Cerebras runs. No labels, case records, event identifiers or permissions."""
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
from v62.qa import MASKS, LABELS, prepare as old_prompt
from v62.questions import bank, row, TERMS
from .engine import (OUT,HERE,OPS,JOIN,FORM,INTENTS,Plan,questions,roots,fetch,digest)

PLANNER = """Convert each Vietnamese question into a typed query. Do not answer it.
The engine extracts every explicit rule or clause in order of mention, including repeats.
Use left for the first and right for the second. M lists concepts mentioned at that
clause. R lists all outgoing references including annexes. RM lists concepts in the
destinations of one reference hop. RR lists references made by those destinations.
Choose the steps capturing the meaning, not just keywords. For a single start use
right '-' and join 'take'. For two starts use join 'both' for intersection,
'minus' for first result minus second, 'reverse' for second minus first.
Form 'count' counts unique results, 'list' asks for the full set. For anything
not answerable by those operations (dates, names, real events, laws, predictions),
return form 'unknown', left and right '-', join 'take'. Return items keyed by ID."""

CLASSIFIER = """Identify the intent of each Vietnamese auditor question. Do not infer case facts.
status = technical label or result. exact = whether all direct citations needed for proof
are available. diagnostic = whether there is a reconciliation anchor. partial = whether
only a fragment of evidence is shown. unknown = none of these. Return items by ID."""

READER = """Answer each Vietnamese question using only its own four rows. Each start
is the resolved primary clause for a rule or a numbered clause in mention order.
M contains all directly mentioned concepts, R all outgoing references including annexes.
U is the parent, P children. An absent field is an empty set, missing required rows
mean UNKNOWN. For concepts of referred clauses, follow R then M, taking union over
all branches. For further references follow R twice. Respect direction of set difference.
Return the exact set as comma-separated aliases from the rows, or a single decimal
integer for counts. EMPTY means a proven empty set. Do not use EMPTY for missing facts.
Use UNKNOWN for unsupported topics, case details, or missing evidence. Cite the sorted
local row indices used as sources for all hops (e.g. '13'), including both sides of
differences and all branches. Never cite an endpoint unless read. UNKNOWN cites ''.
No explanations, no legal opinions. Return items by ID."""


def schema(ids,fields):
    definitions = {k:{"type":"string",**({"enum":list(v)} if v else {})}
                   for k,v in fields.items()}
    record = dict(type="object",properties=definitions,required=list(fields),additionalProperties=False)
    body = {"type":"object","additionalProperties":False,"required":["items"],
            "properties":{"items":{"type":"object","required":list(ids),"additionalProperties":False,
                          "properties":{i:{"$ref":"#/$defs/res"} for i in ids}}},
            "$defs":{"res":record}}
    return {"type":"json_schema","json_schema":{"name":"vi_policy","strict":True,"schema":body}}


def public_prompt(stage,ids,plans=None):
    texts = questions("case_vi.txt" if stage=="case" else "vi.txt")
    data = {i:texts[i] for i in ids}
    if stage=="case":
        instruction = CLASSIFIER
        fields = {"intent":INTENTS}
    elif stage=="parse":
        instruction = PLANNER
        fields = dict(left=OPS,right=OPS,join=JOIN,form=FORM)
    elif stage in ("graph","lookup"):
        instruction = READER
        fields = {"answer":None,"cite":MASKS}
        for i,text in data.items():
            docs = fetch(text,Plan.parse(text,plans.get(i)),stage)
            data[i] = dict(text=text,starts=roots(text),
                           rows={str(j):row(a) for j,a in enumerate(docs,1)})
    else:
        raise ValueError("Invalid public stage")
    return [dict(role="system",content=instruction),
            dict(role="user",content=json.dumps(data,ensure_ascii=False,separators=(",",":")))],schema(ids,fields)


def sanitize(stage,raw):
    if type(raw)!=dict:
        return {}
    expected = {"case":{"intent":INTENTS},"parse":dict(left=OPS,right=OPS,join=JOIN,form=FORM),
                "old":{"answer":LABELS,"cite":MASKS}}.get(stage,{"answer":None,"cite":MASKS})
    if set(raw)!=set(expected) or any(type(raw[k])!=str or (v and raw[k] not in v)
                                      for k,v in expected.items()):
        return {}
    if stage in ("graph","lookup"):
        symbols = raw["answer"].replace(" ","").strip(",").split(",")
        if not 1<=len(symbols)<=40 or any(s not in set(TERMS.values())|{"EMPTY","UNKNOWN",
                "AnnexI","AnnexII","AnnexIII"} and not
                (s.replace(".","",1).isdigit() and len(s)<=6) for s in symbols):
            return {}
        raw = raw | {"answer":",".join(sorted(set(symbols)))}
    return raw


def run(folder,client=None,token=None):
    folder.mkdir(parents=True,exist_ok=True)
    outputs = {}
    log = []
    def batch(stage,b,ids,packet):
        messages,fmt = packet
        pin = key(MODEL,messages,fmt)
        path = folder/f"{stage}_{b}.json"
        if not path.exists():
            if client is None:
                raise ValueError("Incomplete cache: "+path.name)
            obj,usage = request(client,token,messages,fmt)
            if type(obj)!=dict or set(obj)!=set(ids):
                obj = {}
            write(path,dict(pin=pin,usage=usage,entries={i:sanitize(stage,obj.get(i)) for i in ids}))
        saved = json.loads(path.read_bytes())
        if saved["pin"]!=pin or set(saved["entries"])!=set(ids):
            raise ValueError("Changed question or prompt")
        outputs.setdefault(stage,{}).update(saved["entries"])
        log.append({"stage":stage,"batch":b,"pin":pin,**saved["usage"]})
        print(stage,b,len(ids),sum(bool(v) for v in saved["entries"].values()),flush=True)
    case_ids = list(questions("case_vi.txt"))
    batch("case",0,case_ids,public_prompt("case",case_ids))
    ids = list(questions())
    for b in range(6):
        part = ids[b::6]
        batch("parse",b,part,public_prompt("parse",part))
    old = bank()
    for b in range(6):
        part = ids[b::6]
        for stage in (("old","graph","lookup") if b%2==0 else ("lookup","graph","old")):
            if stage=="old":
                q = {it.qid:it.query for it in old[b::6]}
                batch(stage,b,list(q),old_prompt(q,"graph"))
            else:
                batch(stage,b,part,public_prompt(stage,part,outputs["parse"]))
    report = dict(model=MODEL,outputs=outputs,calls=log,code={s:digest(HERE/s) for s in
                  ("vi.txt","case_vi.txt","engine.py","live.py")})
    path = folder/"runs.json"
    if not path.exists():
        write(path,report)
    elif json.loads(path.read_bytes())!=report:
        raise ValueError("Saved output drift")
    return report


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--interactive",action="store_true")
    p.add_argument("--offline",action="store_true")
    args = p.parse_args()
    if args.offline:
        run(args.out/"live")
    else:
        import httpx
        if args.interactive:
            if not sys.stdin.isatty():
                raise ValueError("Interactive terminal required")
            token = getpass.getpass("Cerebras key (hidden): ").strip()
        else:
            token = os.environ.get("CEREBRAS_API_KEY","").strip()
        if not token:
            raise ValueError("Set CEREBRAS_API_KEY or --interactive")
        with httpx.Client(timeout=65,follow_redirects=False) as client:
            run(args.out/"live",client,token)
