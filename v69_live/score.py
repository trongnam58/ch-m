"""Rebuild decisions from Cerebras receipts. This module makes no API calls."""
from collections import Counter
import csv
import json
import sys
from pathlib import Path
from statistics import mean, median

from . import SOURCE, MODEL, OUT, ROOT
from .run import RUN, JOURNAL, REQUESTS, records, inputs
from .batches import PACKETS, CALLS
from .transport import sha, encode
from .graph import packet, parse, retrieve, LABELS
from v66.run import score, as_csv, require
from v66.bounds import GAP, SKIP
from v69.policy import classify
from v69.service import summary as viewer_summary
from v60.policy import Grant
from v5.graph import CASE, identifier

HERE = Path(__file__).parent
RESULTS = RUN / "report"
ARMS = ("offline", "llm_graph", "live_checked")
ORIGINS = ("BPIC2017_REAL", "SEMANTIC_FAULT_INJECTION", "SYNTHETIC")


def no_network(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "subprocess.Popen"):
        raise RuntimeError("Offline scoring only")
    if event == "open" and isinstance(args[0], str):
        p = Path(args[0]).resolve()
        if p == SOURCE or p == ROOT / "data/processed/loan_policy_2008_48.json":
            return
        if (p.suffix.casefold() in {".parquet", ".xes"} or ROOT / "data" in p.parents
                or "neuron_symbolic_mde" in (part.lower() for part in p.parts)):
            raise RuntimeError("Auxiliary data source forbidden")


def verify_requests(x):
    spec = json.loads((HERE / "protocol.json").read_bytes())
    amend = json.loads((HERE / "amendment.json").read_bytes())
    require(sha(REQUESTS.read_bytes()) == spec["request_file_sha256_lf"], "Original prompts changed")
    require(sha(PACKETS.read_bytes()) == amend["batch_file_sha256_lf"], "Batch prompts changed")
    frozen = records(REQUESTS)
    require(sorted(r["row"] for r in frozen) == list(range(1,301)), "Missing prompt")
    packet_by_row = {r["row"]:r for r in frozen}
    for i, args in enumerate(x,1):
        one = packet_by_row[i]
        require(one["payload"] == packet(*args) and sha(encode(one["payload"]).encode()) == one["sha256"],
                "Retrieval changed")
    assignments = {}
    for i in amend["single_rows"]:
        assignments[(i,)] = (packet_by_row[i]["sha256"], {"":i})
    for group in records(PACKETS):
        body = group["payload"]
        slots = group["slots"]
        texts = json.loads(body["messages"][1]["content"])
        require(list(slots.values()) == group["rows"] and set(texts) == set(slots), "Slots changed")
        require(sha(encode(body).encode()) == group["sha256"], "Batch payload SHA mismatch")
        for k,i in slots.items():
            original = packet_by_row[i]["payload"]
            require(texts[k] == json.loads(original["messages"][1]["content"]), "Evidence changed")
            require(body["messages"][0]["content"].startswith(original["messages"][0]["content"]),
                    "Instruction changed")
        assignments[tuple(group["rows"])] = (group["sha256"],slots)
    require(sorted(i for rows in assignments for i in rows) == list(range(1,301)), "Row overlap")
    return assignments


def receipts(assignments):
    all_events = records(JOURNAL) + records(CALLS)
    starts, ends, successful, answers, summary = {}, {}, set(), {}, []
    for e in all_events:
        call = e["call"]
        ids = tuple(e["rows"])
        pin, slots = assignments[ids]
        require(e["payload_sha256"] == pin and e["model"] == MODEL and e["method"] == "POST",
                "API request identity mismatch")
        if e["phase"] == "start":
            require(call not in starts, "Duplicate call start")
            starts[call] = e
            continue
        require(call in starts and call not in ends and e["rows"] == starts[call]["rows"], "Unpaired API call")
        ends[call] = e
        usage = e.get("usage") or {}
        summary.append(dict(call=call, started_utc=starts[call]["time"], ended_utc=e["time"],
                            attempt=e["trial"], slot=e["slot"], http_status=e["status"], n=len(ids),
                            rows=" ".join(map(str,ids)), model=e.get("returned_model",""),
                            request_id=e.get("headers",{}).get("x-request-id",""),
                            response_id=e.get("response_id",""), finish=e.get("finish_reason",""),
                            prompt_tokens=usage.get("prompt_tokens",""),
                            completion_tokens=usage.get("completion_tokens",""),
                            total_tokens=usage.get("total_tokens",""), elapsed_ms=e["elapsed_ms"],
                            payload_sha256=pin, response_sha256=e.get("response_sha256",""),
                            error=e.get("error_code") or e.get("exception","")))
        if e["status"] != 200:
            continue
        require(ids not in successful, "More than one successful response to same group")
        successful.add(ids)
        try:
            content = json.loads(e["content"])
        except (KeyError, TypeError, ValueError):
            content = None
        if len(ids) == 1:
            content = {"":content}
        for k,i in slots.items():
            require(i not in answers, "Duplicate answer")
            record = content.get(k) if isinstance(content,dict) and set(content)==set(slots) else None
            result = parse(encode(record)) if e.get("finish_reason") == "stop" else None
            answers[i] = (call, e.get("response_id",""), k, result)
    require(set(starts) == set(ends), "API call still in progress")
    require(set(assignments) == {tuple(e["rows"]) for e in ends.values()}, "Not all groups attempted")
    return answers, summary


def decide(i, item, reply):
    events, code, chunk = item
    response, response_id, slot, obj = reply or ("","","",None)
    graph = retrieve(chunk["article_id"])
    local = classify(events, code, chunk["text"])
    raw = obj["verdict"] if obj else SKIP
    cited = bool(obj and obj["root"] == graph["root"] and obj["concept"] in graph["mentions"])
    if not reply:
        why = "no_http_success"
    elif not obj:
        why = "invalid_output"
    elif not cited:
        why = "invalid_citation"
    elif raw != local.prediction:
        why = "symbolic_disagreement"
    else:
        why = "accepted"
    checked = raw if why == "accepted" else SKIP
    proof = local.strict.label if local.strict.label != GAP else "UNRESOLVED"
    # Exercise the original disclosure boundary independently, without inventing event IDs.
    ids = frozenset(filter(None,(identifier(e.get("EventID")) for e in events)))
    grant = Grant(events[0].get(CASE), "auditor", "audit", True, False, False, ids)
    viewer = viewer_summary(events, grant, code, chunk["text"])["kind"]
    return dict(row=i, rule=code, root=graph["root"], call=response, response_id=response_id,
                linked_clauses=len(graph["refers_to"]),linked_terms=len(graph["related_terms"]),
                valid_event_ids=len(ids),viewer_level=grant.level(grant.case) or "NONE",viewer_result=viewer,
                slot=slot, graph_citation=int(cited), cited_root=obj["root"] if obj else "",
                cited_concept=obj["concept"] if obj else "", offline=local.prediction,
                model_reason=obj["reason"] if obj else "",
                llm_graph=raw, live_checked=checked, check=why, strict_offline=proof,
                strict_live=checked if checked == proof else "UNRESOLVED")


def evaluate():
    x = inputs()
    assignments = verify_requests(x)
    replies, calls = receipts(assignments)
    predictions = [decide(i, item, replies.get(i)) for i, item in enumerate(x,1)]
    # Post-inference join. Only now inspect origin, split, gold and the previous export.
    data = json.loads(SOURCE.read_bytes())
    with (ROOT / "research/iciit2027/v69/items.csv").open(encoding="utf-8",newline="") as f:
        previous = list(csv.DictReader(f))
    rows = []
    for pred,q,old in zip(predictions,data,previous,strict=True):
        origin = next(o for o in ORIGINS if q["trace_origin"].startswith(o + "_"))
        gold = q["ground_truth_label"]
        require(gold in LABELS and (str(pred["row"]),pred["rule"],q["dataset_split"],gold,
                pred["offline"],pred["strict_offline"]) ==
                (old["row"],old["rule"],old["split"],old["gold"],old["v69"],old["strict"]),
                "Changed row/label or offline baseline")
        rows.append(dict(**pred,origin=origin,split=q["dataset_split"],gold=gold))
    require([sum(r["origin"] == name for r in rows) for name in ORIGINS] == [224,60,16], "Origins")
    return rows,calls


def report(rows, calls):
    groups = {"all":rows}
    for origin in ORIGINS:
        groups[origin] = [x for x in rows if x["origin"] == origin]
    groups["other_76"] = [r for r in rows if r["origin"] != ORIGINS[0]]
    for split in ("dev","heldout_test"):
        part = [r for r in rows if r["split"] == split]
        groups[split] = part
        groups["real_" + split] = [r for r in part if r["origin"] == ORIGINS[0]]
    groups["first_singles"] = [r for r in rows if r["slot"] == ""]
    groups["batched"] = [r for r in rows if r["slot"] != ""]
    metrics,classes,rules = [],[],[]
    for name, part in groups.items():
        for arm in ARMS:
            m, c = score(part,arm)
            answered = m["n"] - m["no_output"]
            valid = sum(r["graph_citation"] for r in part) if arm != "offline" else "NA"
            cert = {"offline":"strict_offline","live_checked":"strict_live"}.get(arm)
            proofs = sum(r[cert] != "UNRESOLVED" for r in part) if cert else "NA"
            metrics.append(dict(group=name, arm=arm, n=m["n"],correct=m["correct"],
                                accuracy=m["accuracy"], macro_f1=m["macro_f1"],
                                no_output=m["no_output"], answered=answered,
                                answered_acc=round(100*m["correct"]/answered,5) if answered else "NA",
                                citation_link_valid=valid,certified=proofs))
            classes.extend(dict(group=name, arm=arm, **x) for x in c)
    for code in sorted({r["rule"] for r in rows}):
        part = [x for x in rows if x["rule"] == code]
        rules.append(dict(rule=code,n=len(part),real=sum(r["origin"] == ORIGINS[0] for r in part),
                          **{arm:score(part,arm)[0]["correct"] for arm in ARMS},
                          disagreements=sum(r["check"]=="symbolic_disagreement" for r in part),
                          invalid_citations=sum(not r["graph_citation"] for r in part)))
    summary = dict(rows=len(rows), posts=len(calls), unique_responses=len({c["response_id"] for c in calls if c["response_id"]}),
                   http=Counter(str(c["http_status"]) for c in calls), finishes=Counter(c["finish"] for c in calls),
                   decisions=Counter(x["check"] for x in rows), start=calls[0]["started_utc"], end=calls[-1]["ended_utc"],
                   viewer_outcomes=Counter(x["viewer_level"]+"_"+x["viewer_result"] for x in rows),
                   with_related_terms=sum(x["linked_terms"]>0 for x in rows),
                   latency_ms_median=median(c["elapsed_ms"] for c in calls),
                   latency_ms_mean=round(mean(c["elapsed_ms"] for c in calls),1),
                   **{k:sum(int(c[k] or 0) for c in calls) for k in ("prompt_tokens","completion_tokens","total_tokens")})
    csvs = dict(items=rows,real_224=groups[ORIGINS[0]],metrics=metrics,classes=classes,rules=rules,calls=calls)
    issues = [r for r in rows if r["check"] != "accepted" or r["llm_graph"] != r["gold"]]
    csvs["issues"] = issues
    files = {k+".csv": as_csv(v) if v else as_csv(rows[:1]).splitlines()[0]+"\n" for k,v in csvs.items()}
    files["usage.json"] = json.dumps(summary,indent=2,sort_keys=True)+"\n"
    hashes = {p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in
              (JOURNAL,CALLS,REQUESTS,PACKETS,OUT/"discovery.jsonl",*HERE.glob("*.py"),*HERE.glob("*.json"))}
    files["manifest.json"] = json.dumps(hashes,indent=2,sort_keys=True)+"\n"
    return files,summary,metrics


def main():
    sys.addaudithook(no_network)
    rows,calls = evaluate()
    files,summary,metrics = report(rows,calls)
    RESULTS.mkdir(exist_ok=True)
    for name, body in files.items():
        path = RESULTS / name
        if path.exists() or "--verify" in sys.argv:
            require(path.read_text(encoding="utf-8")==body,"Changed result: "+name)
        else:
            with path.open("x",encoding="utf-8",newline="\n") as f:
                f.write(body)
    print(encode(summary))
    for m in metrics:
        if m["group"] in ("all",*ORIGINS,"dev","heldout_test","real_heldout_test"):
            print(m["group"],m["arm"],m["correct"],m["n"],m["accuracy"],m["macro_f1"],m["no_output"],m["certified"])
    print("Checked",len(files),"files")


if __name__ == "__main__":
    main()
