"""Cerebras only. One durable start/finish pair per HTTP attempt, including errors."""
import getpass
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from . import OUT, MODEL

HOST = "https://api.cerebras.ai/v1/"
META = ("x-request-id", "x-cerebras-request-id", "retry-after", "date",
        "x-ratelimit-limit-requests-day", "x-ratelimit-remaining-requests-day",
        "x-ratelimit-limit-tokens-day", "x-ratelimit-remaining-tokens-day",
        "x-ratelimit-limit-tokens-minute", "x-ratelimit-remaining-tokens-minute")


def utc():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def append(path, item):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(encode(item) + "\n")
        f.flush()
        os.fsync(f.fileno())


def credentials():
    if not sys.stdin.isatty():
        raise RuntimeError("A hidden terminal prompt is required")
    line = getpass.getpass("Cerebras credential(s), separated by spaces (hidden): ")
    keys = [s.strip().rstrip(chr(92)) for s in line.split()]
    if not keys or any(not s.isascii() or len(s) < 20 for s in keys):
        raise ValueError("Credential format")
    return list(dict.fromkeys(keys))


def request(client, secret, slot, path, packet=None, rows=(), trial=1):
    url = HOST + ("models" if packet is None else "chat/completions")
    method = "GET" if packet is None else "POST"
    payload = encode(packet).encode() if packet is not None else b""
    call = uuid4().hex
    base = dict(call=call, method=method, url=url, trial=trial, slot=slot, rows=list(rows),
                payload_sha256=sha(payload), model=packet.get("model") if packet else None)
    append(path, dict(**base, phase="start", time=utc()))
    started = time.monotonic()
    meta = dict(**base, phase="end", status=None)
    content = None
    try:
        r = client.request(method, url, headers={"Authorization": "Bearer " + secret,
                           "Content-Type": "application/json"}, content=payload)
        meta.update(status=r.status_code, response_sha256=sha(r.content),
                    headers={k:v for k,v in r.headers.items() if k.lower() in META
                             or k.lower().startswith("x-ratelimit-")})
        body = r.json()
        if r.status_code != 200:
            err = body.get("error", body)
            meta["error_code"] = str(err.get("code", err.get("type", "")))[:75] if isinstance(err, dict) else "HTTP"
            msg = err.get("message", err.get("detail", "")) if isinstance(err, dict) else ""
            if isinstance(msg, str) and secret not in msg and "csk-" not in msg.lower():
                meta["error_message"] = msg[:270]
        elif not packet:
            meta["models"] = [x["id"] for x in body["data"]]
        else:
            choice = body["choices"][0]
            content = choice["message"]["content"]
            meta.update(response_id=body.get("id"), returned_model=body.get("model"),
                        finish_reason=choice.get("finish_reason"), usage=body.get("usage", {}),
                        created=body.get("created"), system_fingerprint=body.get("system_fingerprint"))
            # Do not retain reasoning traces or raw HTTP headers.
            if isinstance(content, str):
                meta["content"] = content
    except (httpx.HTTPError, ValueError, IndexError, TypeError, KeyError, AttributeError) as exc:
        meta["exception"] = type(exc).__name__
    finally:
        meta.update(elapsed_ms=round((time.monotonic()-started)*1000), time=utc())
        if secret in encode(meta) or "csk-" in encode(meta).lower():
            meta = dict(**base, phase="end", time=utc(), status=None, exception="sensitive_output")
            content = None
        append(path, meta)
    return meta, content


def session():
    return httpx.Client(timeout=httpx.Timeout(80, connect=15), follow_redirects=False,
                        trust_env=False)


if __name__ == "__main__":
    keys = credentials()
    with session() as client:
        for n, k in enumerate(keys, 1):
            info, _ = request(client, k, n, OUT / "discovery.jsonl")
            print({x:info.get(x) for x in ("slot","status","models","error_code","exception")}, flush=True)
            if MODEL in info.get("models", []):
                break
