"""Read the full API journal and align each response to the exact group and slot sent."""
import json
from datetime import datetime
from v69_live.transport import HOST, sha, encode
from .run import check
from . import MODEL


def map_calls(groups, journal):
    expected = {tuple(g["rows"]):g for g in groups}
    check(len(expected)==len(groups),"Duplicate expected group")
    starts,ends,success,ids,answers,log = {},set(),set(),set(),{},[]
    for e in journal:
        call=e["call"]
        rows=tuple(e["rows"])
        is_post=e["method"]=="POST"
        check(e["method"] in ("POST","GET"),"Unexpected method")
        check(e["url"]==HOST+("chat/completions" if is_post else "models"),"Wrong API target")
        if is_post:
            check(rows in expected and e["model"]==MODEL,"Unregistered group or model")
            g=expected[rows]
            check(e["payload_sha256"]==g["sha256"]==sha(encode(g["payload"]).encode()),"Wrong payload")
        else:
            check(not rows and e["payload_sha256"]==sha(b""),"Case data in discovery request")
        if e["phase"]=="start":
            check(call not in starts and rows not in success,"Duplicate start or post-success attempt")
            starts[call]=e
            continue
        check(e["phase"]=="end" and call in starts and call not in ends,"Unpaired end record")
        ends.add(call)
        s=starts[call]
        check(all(e[k]==v for k,v in s.items() if k not in ("time","phase")),"Attempt pairing mismatch")
        check(datetime.fromisoformat(e["time"])>=datetime.fromisoformat(s["time"]),"Clock order")
        log.append(dict(started_utc=s["time"],**e))
        if e["status"]!=200 or not is_post:
            continue
        check(rows not in success,"Multiple successful completions for same group")
        success.add(rows)
        rid=e.get("response_id")
        check(rid and rid not in ids and e.get("returned_model")==MODEL,"Unexpected response identity")
        ids.add(rid)
        usage=e["usage"]
        check(usage["total_tokens"]==usage["prompt_tokens"]+usage["completion_tokens"],"Wrong usage")
        try:
            result=json.loads(e["content"]) if e.get("finish_reason")=="stop" else None
        except (TypeError,ValueError,KeyError):
            result=None
        if len(rows)==1:
            result={"":result}
        valid=isinstance(result,dict) and set(result)==set(g["slots"])
        for slot,n in g["slots"].items():
            check(n not in answers,"Repeated row")
            answers[n]=(call,rid,slot,result[slot] if valid else None)
    check(set(starts)==ends,"API still in progress")
    check(success==set(expected),"Missing completed groups. Resume only missing calls.")
    check(set(answers)=={i for g in groups for i in g["rows"]},"Incomplete row assignment")
    return answers,log


def call_table(log):
    result=[]
    for e in log:
        u=e.get("usage",{})
        result.append(dict(call=e["call"],method=e["method"],started_utc=e["started_utc"],
            ended_utc=e["time"],trial=e["trial"],key_slot=e["slot"],http_status=e["status"],
            n=len(e["rows"]),rows=" ".join(map(str,e["rows"])),model=e.get("returned_model",e.get("model")),
            request_id=e.get("headers",{}).get("x-request-id",""),response_id=e.get("response_id",""),
            finish=e.get("finish_reason",""),elapsed_ms=e["elapsed_ms"],
            **{k:u.get(k,"") for k in ("prompt_tokens","completion_tokens","total_tokens")},
            payload_sha256=e["payload_sha256"],response_sha256=e.get("response_sha256",""),
            error=e.get("error_code") or e.get("exception","")))
    return result
