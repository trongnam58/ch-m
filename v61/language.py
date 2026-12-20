"""Compare frozen prompts with semantic source choices on public signatures only."""
import argparse
import getpass
import json
import os
import sys
import time
from collections import Counter

from v5.graph import catalog, key, sha
from v60 import RULES
from v60 import language as base
from v60.run import write
from .run import BASE, OUT, Path

# A permutation-independent change of vocabulary. No per-query choice filtering.
NAMES = ("call_completion", "dispatch_receipt", "accepted_offer_credit",
         "requested_amount", "monthly_cost")
CODES = {name:str(i) for i,name in enumerate(NAMES)}
ARMS = ("graph", "v60_graph", "lookup", "indicator", "graph_reverse", "graph_rotate",
        "v60_graph_repeat", "lookup_reverse", "lookup_rotate")


def prepare(batch, arm):
    if arm not in ARMS:
        raise ValueError("Unknown condition")
    fmt = base.schema()
    if arm.startswith("v60_"):
        return base.combined(batch, "graph"), fmt
    mode = arm.split("_")[0]
    system, user = base.combined(batch, mode)
    data = json.loads(user["content"])
    order = list(NAMES)
    if arm.endswith("_reverse"):
        order.reverse()
    if arm.endswith("_rotate"):
        order = order[2:]+order[:2]
    original = data["checklists"]
    data["checklists"] = {name: original[CODES[name]] for name in order}
    if mode == "graph":
        for code, doc in data["rules"].items():
            rule = catalog()[code]
            # Traverse the public rule -> activity and guard edges. No trace fields.
            doc["activities"] = [a for a in (rule.a,rule.b) if a]
            doc["guard_field"] = rule.guard[0] if rule.guard else None
    fields = fmt["json_schema"]["schema"]["properties"]["items"]["items"]["properties"]
    fields["source"]["enum"] = order
    system["content"] += (
        " For source, match the indicator's primary observable to the checklist text. "
        "Use the literal English checklist key. Multiple rules can share an article. "
        "Ignore the position and numbering of rules and checklists.")
    user["content"] = json.dumps(data, ensure_ascii=False)
    return [system,user], fmt


def score(batch, items, arm):
    if type(items) is not list or len(items) != len(batch):
        items = [None]*len(batch)
    checks = {}
    for sig, item in zip(batch, items, strict=True):
        if not arm.startswith("v60_") and isinstance(item,dict):
            source = item.get("source")
            # The reverse mapping does not depend on the question or reference.
            item = item | {"source": CODES.get(source) if type(source) is str else None}
        checks["/".join(sig)] = base.check(*sig,item)
    return checks


def request(client, token, messages, fmt):
    import httpx
    packet = dict(model=base.MODEL, messages=messages, temperature=0, reasoning_effort="low",
                  response_format=fmt, max_completion_tokens=4200)
    for attempt in range(5):
        try:
            resp = client.post(base.ENDPOINT,headers={"Authorization":"Bearer "+token},json=packet)
        except httpx.TransportError:
            time.sleep(2+attempt)
            continue
        if resp.status_code in (429,500,502,503,504):
            delay = resp.headers.get("retry-after","")
            time.sleep(min(65,max(6,int(delay) if delay.isdigit() else 20*(attempt+1))))
            continue
        if resp.status_code != 200:
            raise RuntimeError(f"Cerebras HTTP {resp.status_code}")
        body = resp.json()
        usage = {k:body.get("usage",{}).get(k,0) for k in ("prompt_tokens","completion_tokens")}
        try:
            items = json.loads(body["choices"][0]["message"]["content"]).get("items",[])
        except (ValueError,TypeError,AttributeError,KeyError,IndexError):
            items = []
        return items, usage
    raise RuntimeError("Provider unavailable after five attempts")


def run(client, token, split, root):
    published = json.loads((BASE / (split+".json")).read_bytes())["comparison"]
    counts = base.signatures(published)
    batch = sorted(counts)
    target = root / split / "language"
    target.mkdir(exist_ok=True,parents=True)
    arms = {}
    for arm in (ARMS[:3] if split=="dev" else ARMS):
        messages, fmt = prepare(batch,arm)
        digest = key(base.MODEL,messages,fmt)
        path = target / (arm+".json")
        if not path.exists():
            items,usage = request(client,token,messages,fmt)
            entries = score(batch,items,arm)
            write(path,dict(prompt_digest=digest,entries=entries,usage=usage))
        saved = json.loads(path.read_bytes())
        if (saved["prompt_digest"] != digest or set(saved["entries"]) != {"/".join(s) for s in batch}):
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
        print(split, arm, totals["accepted"], "/", len(batch), "source", totals["source"],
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
