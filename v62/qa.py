"""Live public-policy evaluation. No event log, private inputs or gold fields in requests."""
import argparse
import getpass
import json
import os
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

from v5.graph import ROOT, key, sha
from v60.language import MODEL
from v60.run import write
from v61.language import request
from .questions import FILE, audit_bank, bank, prompt_row, retrieve

DEST = ROOT/"results/loan/workflow_v62/qa"
ARMS = ("lookup","expand","graph")
LABELS = ("A","B","C","NONE","UNKNOWN")
MASKS = [""]+["".join(p) for i in range(1,5) for p in combinations("1234",i)]
INSTRUCTION = (
    "Answer each closed-world policy query separately. Only use that query's four rows. "
    "Walk starts at the given primary section after '='. Execute hops left to right. "
    "R takes *all* R references, RP only R references containing a dot, "
    "RA only R references that are whole numeric article IDs (exclude Annex and dotted IDs). "
    "U goes to parent article. Pn selects the child in P ending in dot n. M returns all mentioned terms. "
    "At branches take union. '&' means intersect the final results of both walks. "
    "A, B and C are the first, second and third option. Pick the single reachable option. "
    "If all required rows were supplied but none match, answer NONE. If a source row needed to "
    "execute any hop is missing, answer UNKNOWN and cite an empty string. Do not borrow rows "
    "from other questions. A missing field in a supplied row is an empty list. "
    "For every answer including NONE cite ALL local source row numbers used for all hops, "
    "including both walks and all branches, sorted without duplicates or separators. "
    "Example: if sources were rows 3 and 1 use '13'. Do not cite a final target unless it "
    "was also used as a source. Return items keyed by the supplied question IDs.")


def prepare(queries,arm):
    data = {qid:prompt_row(q,arm) for qid,q in queries.items()}
    record = {"type":"object","required":["answer","cite"],"additionalProperties":False,
              "properties":{"answer":{"type":"string","enum":list(LABELS)},
                            "cite":{"type":"string","enum":MASKS}}}
    obj = {"type":"object","additionalProperties":False,"required":list(data),
           "properties":{q:{"$ref":"#/$defs/answer"} for q in data}}
    schema = {"type":"object","additionalProperties":False,"required":["items"],
              "$defs":{"answer":record},"properties":{"items":obj}}
    fmt = {"type":"json_schema","json_schema":{"name":"policy_qa","strict":True,"schema":schema}}
    messages = [{"role":"system","content":INSTRUCTION},
                {"role":"user","content":json.dumps(data,separators=(",",":"))}]
    return messages,fmt


def mark(item,arm,response):
    docs = retrieve(item.query,arm)
    complete = item.support<=set(docs)
    answer = ("NONE" if item.answer=="NONE" else "ABC"[item.query.choices.index(item.answer)])
    ok = (isinstance(response,dict) and set(response)=={"answer","cite"}
          and response["answer"] in LABELS and response["cite"] in MASKS)
    prediction = response["answer"] if ok else "INVALID"
    cited = [docs[int(j)-1] for j in response["cite"]] if ok else []
    correct = answer==prediction
    exact = set(cited)==item.support
    return dict(qid=item.qid,family=item.family,retrieved=docs,complete=complete,
                answer=prediction,cited=cited,correct=correct,exact_citations=exact,
                grounded=correct and exact,abstained=prediction=="UNKNOWN",
                appropriate_abstention=prediction=="UNKNOWN" and not complete and not cited,
                unsupported=not complete and prediction not in ("UNKNOWN","INVALID"),
                valid=ok)


def summarize(records):
    return {k:sum(int(r[k]) for r in records) for k in
            ("complete","correct","exact_citations","grounded","abstained",
             "appropriate_abstention","unsupported","valid")} | {"n":len(records)}


def evaluate(client,token,folder):
    items = bank()
    audit_bank(items)
    folder.mkdir(parents=True,exist_ok=True)
    reports = {arm:[] for arm in ARMS}
    tokens = {arm:Counter() for arm in ARMS}
    # Interleave families and alternate arm order. Same identifiers, options and schema.
    for b in range(6):
        batch = items[b::6]
        keys = [item.qid for item in batch]
        for arm in ARMS[b%3:]+ARMS[:b%3]:
            msgs,fmt = prepare({item.qid:item.query for item in batch},arm)
            digest = key(MODEL,msgs,fmt)
            path = folder/f"{arm}_{b}.json"
            if not path.exists():
                obj,usage = request(client,token,msgs,fmt)
                if type(obj)!=dict or set(obj)!=set(keys):
                    obj = {}
                safe = {qid:obj[qid] for qid in keys if qid in obj and type(obj[qid])==dict
                        and set(obj[qid])=={"answer","cite"} and obj[qid]["answer"] in LABELS
                        and obj[qid]["cite"] in MASKS}
                write(path,dict(digest=digest,usage=usage,responses=safe))
            saved = json.loads(path.read_bytes())
            if digest!=saved["digest"]:
                raise ValueError("Cache mismatch")
            result = [mark(it,arm,saved["responses"].get(it.qid)) for it in batch]
            reports[arm].extend(result)
            tokens[arm].update(saved["usage"])
            print(b,arm,summarize(result)["grounded"],"/",len(batch),flush=True)
    summary = dict(model=MODEL,questions_sha256=sha(FILE.read_bytes().replace(b"\r\n",b"\n")),
                   code={p:sha(Path(__file__).with_name(p).read_bytes().replace(b"\r\n",b"\n"))
                         for p in ("questions.py","qa.py")},arms={})
    for arm in ARMS:
        records = sorted(reports[arm],key=lambda r:r["qid"])
        summary["arms"][arm] = dict(usage=tokens[arm],records=records,metrics=summarize(records))
        print(arm,summarize(records),flush=True)
    path = folder/"summary.json"
    if not path.exists():
        write(path,summary)
    elif json.loads(path.read_bytes())!=summary:
        raise ValueError("Summary mismatch")


def main():
    import httpx
    p = argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=DEST)
    p.add_argument("--interactive",action="store_true")
    args = p.parse_args()
    if args.interactive:
        if not sys.stdin.isatty():
            raise RuntimeError("Interactive terminal required")
        token = getpass.getpass("Cerebras key (hidden): ").strip()
    else:
        token = os.environ.get("CEREBRAS_API_KEY","").strip()
    if not token:
        raise RuntimeError("CEREBRAS_API_KEY or --interactive required")
    with httpx.Client(timeout=65,follow_redirects=False) as client:
        evaluate(client,token,args.out)


if __name__=="__main__":
    main()
