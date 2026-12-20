"""Mid-run transport amendment for a 5 RPM / 150 RPH account.

Retain each first single-case response. Give only never-completed inputs a
new independent output slot, preserving case facts, instructions and order.
"""
import time
from .run import RUN, JOURNAL, records, prepare
from .transport import encode, sha, request, session, credentials, utc

PACKETS = RUN / "batch_requests.jsonl"
CALLS = RUN / "batch_calls.jsonl"
WIDTH = 8
SUFFIX = (" The input is a JSON object keyed by opaque slots. Evaluate each slot independently. "
          "Never compare records or infer a label distribution. Return exactly one assessment "
          "under each original slot. Use at most 18 words per reason.")


def combine(rows, packets):
    sample = packets[rows[0]]
    base = sample["response_format"]["json_schema"]["schema"]
    slots = {f"x{j}": row for j, row in enumerate(rows)}
    inner = {s:base for s in slots}
    fmt = dict(type="json_schema", json_schema=dict(name="assessments", strict=True, schema={
        "type":"object", "properties":inner, "required":list(slots), "additionalProperties":False}))
    # Embed the exact same per-case JSON as in the frozen individual prompts.
    text = "{" + ",".join(encode(s) + ":" + packets[n]["messages"][1]["content"]
                           for s,n in slots.items()) + "}"
    msgs = [dict(role="system", content=sample["messages"][0]["content"] + SUFFIX),
            dict(role="user", content=text)]
    packet = dict(sample, messages=msgs, response_format=fmt, max_completion_tokens=3500)
    return dict(rows=rows, slots=slots, payload=packet, sha256=sha(encode(packet).encode()))


def batches():
    p, order = prepare()
    singles = [m["rows"][0] for m in records(JOURNAL) if m["phase"]=="end" and m["status"]==200]
    if singles != order[:5]:
        raise RuntimeError("The original five observations must remain unchanged")
    left = order[len(singles):]
    groups = [combine(left[i:i+WIDTH], p) for i in range(0,len(left),WIDTH)]
    body = "".join(encode(g) + "\n" for g in groups)
    if PACKETS.exists():
        if body != PACKETS.read_text(encoding="utf-8"):
            raise RuntimeError("Frozen batch changed")
    else:
        with PACKETS.open("x", encoding="utf-8", newline="\n") as f:
            f.write(body)
    return groups


def run():
    groups = batches()
    done = {m["payload_sha256"] for m in records(CALLS) if m["phase"]=="end" and m["status"]==200}
    if len(done) == len(groups):
        print("Already received all API replies.")
        return
    key = credentials()[0]
    with session() as client:
        for j, group in enumerate(groups, 1):
            if group["sha256"] in done:
                continue
            for trial in range(1,5):
                start = time.monotonic()
                meta, _ = request(client, key, 1, CALLS, group["payload"], group["rows"], trial)
                status = meta["status"]
                h = meta.get("headers", {})
                print("batch", j, "HTTP", status, "finish", meta.get("finish_reason"),
                      "tokens", (meta.get("usage") or {}).get("total_tokens"),
                      "id", meta.get("response_id"), "remaining minute",
                      h.get("x-ratelimit-remaining-tokens-minute"), flush=True)
                if status == 200:
                    done.add(group["sha256"])
                    break
                if status not in (429, 408, 500, 502, 503, 504, None) or trial == 4:
                    raise SystemExit("API unavailable; inspect journal before resuming.")
                delay = h.get("retry-after", "")
                delay = float(delay) if delay.replace(".", "", 1).isdigit() else 20 * trial
                if delay > 200:
                    raise SystemExit("Long retry interval")
                time.sleep(max(13, delay + 1))
            if j < len(groups):
                time.sleep(max(0, 12.6 - (time.monotonic() - start)))
    print("Finished batches", len(done), utc(), flush=True)


if __name__ == "__main__":
    run()
