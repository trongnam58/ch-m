"""Constrained Vietnamese generation. Network inputs are public codebook entries only."""
import argparse
import getpass
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from v5.graph import key, clause_index
from .policy import context
from .run import write
from . import RULES


ENDPOINT = "https://api.cerebras.ai/v1/chat/completions"
MODEL = "gpt-oss-120b"
STATE = {
    "SATISFIED": ("Đạt chỉ báo trên dữ liệu quan sát được.", "Nhật ký ghi nhận đủ căn cứ kỹ thuật."),
    "UNKNOWN": ("Chưa đủ căn cứ kết luận.", "Cần kiểm tra thêm trước khi kết luận."),
    "CONFLICT": ("Có mâu thuẫn cần đối soát.", "Cần làm rõ dữ liệu không nhất quán."),
    "INACTIVE": ("Quy tắc không kích hoạt.", "Không ghi nhận mốc kích hoạt quy tắc."),
    "VIOLATION": ("Có phản ví dụ kỹ thuật.", "Nhật ký có bằng chứng trái với chỉ báo."),
}
KINDS = {
    "status": "Chỉ cung cấp trạng thái.",
    "exact": "Các đường dẫn dưới đây là căn cứ được phép xem.",
    "either": "Ít nhất một trong hai đường dẫn sau hợp lệ. Không xác định đường nào.",
    "exists": "Có căn cứ trong phạm vi được xem. Không chỉ rõ từng đường dẫn.",
}
ACTIONS = {
    "R12": "Đối chiếu nhật ký hoàn tất cuộc gọi.",
    "R15": "Đối chiếu biên nhận gửi và liên kết với offer.",
    "R17": "Đối chiếu hồ sơ điểm tín dụng của offer đã chấp nhận.",
    "R20": "Đối chiếu số tiền yêu cầu với chứng từ mở hồ sơ.",
    "R21": "Đối chiếu chi phí tháng của từng offer.",
}
CLAUSES = tuple(sorted({context(k)["clause"] for k in RULES}))


def signatures(report):
    counts = Counter()
    for name, n in report["metrics"].items():
        parts = name.split("/")
        if len(parts) == 4 and parts[1] in {"P0","P1","P2"}:
            code, _, state, kind = parts
            if code not in RULES or state not in STATE or kind not in KINDS:
                raise ValueError("Unknown public signature")
            counts[code, state, kind] += n
    if sum(counts.values()) != report["cohort"]["cases"] * len(RULES) * 3:
        raise ValueError("Incomplete viewer counts")
    return counts


def prompt(code, pairs, arm):
    # Rebuild from pinned public rules. There is no rows/payload string interpolation.
    if (code not in RULES or arm not in ("graph", "indicator", "lookup")
            or not all(s in STATE and k in KINDS for s, k in pairs)):
        raise ValueError("Non-public prompt input")
    doc = context(code)
    info = {"rule": code, "indicator": doc["indicator"]}
    if arm == "lookup":
        info["clause"] = doc["clause"]
    if arm == "graph":
        info.update(doc)
        info["clause_excerpt"] = clause_index()[doc["clause"]]["text"][:650]
    return [
        {"role":"system","content": (
            "Compose Vietnamese technical explanations by selecting only approved phrases. "
            "Respond in JSON with key items, an ordered array, one object per query. "
            "Each object must have exactly five fields: state (copy label), mode (copy mode), "
            "clause (choose the primary article mapping from choices, not a cross-reference), "
            "source (choose the key of the best evidence checklist even for an inactive rule), "
            "style (integer 0 or 1 selecting a faithful Vietnamese status phrase). "
            "Never infer a legal verdict or additional case facts.")},
        {"role":"user","content":json.dumps({
            "public_rule": info, "article_choices": CLAUSES, "status_phrases": STATE,
            "mode_phrases": KINDS, "checklists": {str(i):v for i,v in enumerate(ACTIONS.values())},
            "queries":[{"label":s,"mode":k} for s,k in pairs]},
            ensure_ascii=False, sort_keys=True)},
    ]


def check(code, state, kind, item):
    if not isinstance(item,dict):
        item = {}
    flags = {
        "state": item.get("state") == state,
        "mode": item.get("mode") == kind,
        "clause": item.get("clause") == context(code)["clause"],
        "source": item.get("source") == str(RULES.index(code)),
        "format": set(item) == {"state","mode","clause","source","style"}
                  and type(item.get("style")) is int and item["style"] in (0,1),
    }
    ok = all(flags.values())
    return dict(checks=flags, accepted=ok, style=item["style"] if ok else 0)


def render(payload, cache=None):
    """Only trusted release() output is accepted. The model never writes a citation."""
    if payload["kind"] == "withheld":
        return "Không thể cung cấp thông tin theo yêu cầu này."
    code, state, kind = payload["rule"], payload["status"], payload["kind"]
    doc = context(code)
    signature = "/".join((code,state,kind))
    entry = (cache or {}).get(signature, {})
    style = 1 if entry.get("accepted") is True and entry.get("style") == 1 else 0
    parts = [code + " · " + doc["indicator"], STATE[state][style], KINDS[kind]]
    for i, path in enumerate(payload.get("evidence", ()), 1):
        parts.append(f"({i}) " + ", ".join(e["ref"] + " " + e["activity"] for e in path))
    if state in ("UNKNOWN", "CONFLICT"):
        parts.append(ACTIONS[code])
    parts.append("Tham chiếu " + doc["clause"] + ". Chỉ báo kỹ thuật, chưa kết luận pháp lý.")
    return "\n".join(parts)


def schema():
    fields = {
        "state":{"type":"string","enum":list(STATE)},
        "mode":{"type":"string","enum":list(KINDS)},
        "clause":{"type":"string","enum":list(CLAUSES)},
        "source":{"type":"string","enum":[str(i) for i in range(len(RULES))]},
        "style":{"type":"integer","enum":[0,1]},
    }
    record = {"type":"object","properties":fields,"required":list(fields),
              "additionalProperties":False}
    return {"type":"json_schema","json_schema":{"name":"approved_phrases","strict":True,
            "schema":{"type":"object","properties":{"items":{"type":"array","items":record}},
                      "required":["items"],"additionalProperties":False}}}


def combined(signatures, arm):
    # Keep the same task and choices in both arms. Only the rule context differs.
    queries = []
    docs = {}
    for code,s,k in sorted(signatures):
        system, user = prompt(code,[(s,k)],arm)
        data = json.loads(user["content"])
        docs[code] = data.pop("public_rule")
        queries.append({"rule":code, **data["queries"][0]})
    data.update(queries=queries, rules=docs)
    system["content"] += (" State and mode are the literal query codes. Use the same primary "
                          "article and same source key for every query about the same rule. "
                          "Keep the order across all rules. Never translate a code.")
    return [system,{"role":"user","content":json.dumps(data,ensure_ascii=False,sort_keys=True)}]


def request(client, token, messages, strict=False):
    import httpx
    packet = dict(model=MODEL, messages=messages, temperature=0, max_completion_tokens=2200,
                  reasoning_effort="low", response_format={"type":"json_object"})
    if strict:
        packet.update(response_format=schema(),max_completion_tokens=4200)
    for attempt in range(4):
        try:
            r = client.post(ENDPOINT,headers={"Authorization":"Bearer "+token},json=packet)
            if r.status_code in (429,500,502,503,504):
                wait = r.headers.get("retry-after", "")
                time.sleep(min(65, max(5, int(wait) if wait.isdigit() else 20*(attempt+1))))
                continue
            if r.status_code != 200:
                raise RuntimeError(f"Cerebras HTTP {r.status_code}")
            obj = r.json()
            usage = {k:obj.get("usage",{}).get(k,0) for k in ("prompt_tokens","completion_tokens")}
            content = obj["choices"][0]["message"]["content"]
            try:
                items = json.loads(content).get("items",[])
            except (ValueError, AttributeError, TypeError):
                items = []
            return items if type(items) is list else [], usage
        except httpx.TransportError:
            time.sleep(attempt+1)
    raise RuntimeError("Provider unavailable after four attempts")


def main():
    import httpx
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--pilot", action="store_true",help="Original non-strict dev prompt")
    args = parser.parse_args()
    report = json.loads((args.folder/"compare.json").read_bytes())
    counts = signatures(report)
    if args.interactive:
        if not sys.stdin.isatty():
            raise RuntimeError("An interactive terminal is required")
        token = getpass.getpass("Cerebras key (hidden): ").strip()
    else:
        token = os.environ.get("CEREBRAS_API_KEY","").strip()
    if not token:
        raise RuntimeError("Set CEREBRAS_API_KEY or use --interactive")
    dest = args.folder/("language" if args.pilot else "language_strict")
    dest.mkdir(exist_ok=True)
    summary = {}
    with httpx.Client(timeout=50,follow_redirects=False) as client:
        arms = ("graph","indicator") if args.pilot or report["cohort"]["split"]=="dev" else ("graph","indicator","lookup")
        for arm in arms:
            cache = {}
            totals = Counter()
            for code in (RULES if args.pilot else ("batch",)):
                batch = sorted(x for x in counts if not args.pilot or x[0]==code)
                messages = (prompt(code,[(s,k) for c,s,k in batch],arm) if args.pilot
                            else combined(batch,arm))
                pin = key(MODEL,messages) if args.pilot else key(MODEL,messages,schema())
                path = dest / (arm+"_"+code+".json")
                if not path.exists():
                    items, usage = request(client,token,messages,not args.pilot)
                    if len(items) != len(batch):
                        items = [None]*len(batch)
                    checks = {"/".join((c,s,k)):check(c,s,k,item)
                              for (c,s,k),item in zip(batch,items,strict=True)}
                    write(path,dict(prompt_digest=pin,entries=checks,usage=usage))
                saved = json.loads(path.read_bytes())
                if saved["prompt_digest"] != pin:
                    raise ValueError("Stale language cache")
                cache.update(saved["entries"])
                totals.update(saved["usage"])
                print(arm,code,len(batch),sum(t["accepted"] for t in saved["entries"].values()),flush=True)
            for signature, count in counts.items():
                item = cache["/".join(signature)]
                totals["signatures"] += 1
                totals["requests_represented"] += count
                totals["accepted"] += int(item["accepted"])
                totals["represented_accepted"] += count * item["accepted"]
                totals.update({k:int(v) for k,v in item["checks"].items()})
            summary[arm] = dict(totals=totals, entries=cache)
            print(arm, dict(totals), flush=True)
    output = dest / "summary.json"
    result = dict(model=MODEL, arms=summary, selection=report["cohort"]["selection"])
    if not output.exists():
        write(output,result)
    elif json.loads(output.read_bytes()) != result:
        raise ValueError("Cached summary differs")


if __name__ == "__main__":
    main()
