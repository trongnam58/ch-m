"""A fixed typed response slot per public query. Same choices in every slot."""
import argparse
import getpass
import json
import os
import sys
from collections import Counter
from pathlib import Path

from v5.graph import key, sha
from v60 import language as base
from v60.run import write
from .language import prepare, request, score
from .run import BASE, OUT

ARMS = ("graph","lookup","v60_graph","graph_reverse","graph_rotate",
        "lookup_reverse","lookup_rotate","indicator")


def prepare_slots(batch, arm):
    if arm not in ARMS:
        raise ValueError("Unknown variant")
    messages, fmt = prepare(batch,arm)
    info = json.loads(messages[1]["content"])
    queries = {f"q{i:02d}":q for i,q in enumerate(info["queries"],1)}
    info["queries"] = queries
    messages[1]["content"] = json.dumps(info,ensure_ascii=False)
    messages[0]["content"] = (
        "Select approved Vietnamese technical phrases for each public query. "
        "Return items keyed by each query ID. Copy label to state and copy mode verbatim. "
        "Choose the primary clause mapped to that rule, excluding related clauses. "
        "Match its primary observed indicator to the best checklist and copy that source key, "
        "even for inactive queries. Ignore checklist order. Rules may share an article. "
        "Use the same source and clause for every query with the same rule. "
        "Choose style 0 or 1. Never infer case facts or legal verdicts.")
    schema = fmt["json_schema"]["schema"]
    record = schema["properties"]["items"]["items"]
    schema["$defs"] = {"choice": record}
    schema["properties"]["items"] = {
        "type":"object","additionalProperties":False,"required":list(queries),
        "properties":{q:{"$ref":"#/$defs/choice"} for q in queries}}
    return messages, fmt, list(queries)


def decode(batch, arm, slots, obj):
    if not isinstance(obj,dict) or set(slots) != set(obj):
        return score(batch,[],arm)
    return score(batch,[obj[q] for q in slots],arm)


def run(client,token,split,root):
    published = json.loads((BASE / (split+".json")).read_bytes())["comparison"]
    counts = base.signatures(published)
    batch = sorted(counts)
    target = root / split / "slots"
    target.mkdir(exist_ok=True,parents=True)
    arms = {}
    for arm in (ARMS[:2] if split=="dev" else ARMS):
        messages,fmt,slots = prepare_slots(batch,arm)
        digest = key(base.MODEL,messages,fmt)
        path = target / (arm+".json")
        if not path.exists():
            obj,usage = request(client,token,messages,fmt)
            entries = decode(batch,arm,slots,obj)
            write(path,dict(prompt_digest=digest,entries=entries,usage=usage))
        saved = json.loads(path.read_bytes())
        if saved["prompt_digest"] != digest or set(saved["entries"]) != {"/".join(s) for s in batch}:
            raise ValueError("Stale cache")
        totals = Counter(saved["usage"])
        for sig,count in counts.items():
            entry = saved["entries"]["/".join(sig)]
            totals.update({k:int(v) for k,v in entry["checks"].items()})
            totals["accepted"] += int(entry["accepted"])
            totals["signatures"] += 1
            totals["requests_represented"] += count
            totals["represented_accepted"] += count * entry["accepted"]
        arms[arm] = dict(totals=totals,entries=saved["entries"],prompt_digest=digest)
        print(split,arm,totals["accepted"],"/",len(batch),"source",totals["source"],
              "clause",totals["clause"],flush=True)
    path = target / "summary.json"
    result = dict(model=base.MODEL,arms=arms,selection=published["cohort"]["selection"],
                  code=sha(Path(__file__).read_bytes().replace(b"\r\n",b"\n")))
    if not path.exists():
        write(path,result)
    elif json.loads(path.read_bytes())!=result:
        raise ValueError("Cache differs")


if __name__ == "__main__":
    import httpx
    p = argparse.ArgumentParser()
    p.add_argument("--split",choices=["dev","external","both"],default="both")
    p.add_argument("--interactive",action="store_true")
    p.add_argument("--out",type=Path,default=OUT)
    args = p.parse_args()
    if args.interactive:
        if not sys.stdin.isatty():
            raise RuntimeError("Interactive terminal required")
        token = getpass.getpass("Cerebras key (hidden): ").strip()
    else:
        token = os.environ.get("CEREBRAS_API_KEY","").strip()
    if not token:
        raise RuntimeError("Set CEREBRAS_API_KEY or use --interactive")
    with httpx.Client(timeout=60,follow_redirects=False) as client:
        for split in (("dev","external") if args.split=="both" else (args.split,)):
            run(client,token,split,args.out)
