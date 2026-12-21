"""Explicit opt-in for a bounded Cerebras pilot. The dev scorer never uses HTTP."""

import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

from v83 import release

from .baseline import OUT, digest
from .patterns import body, bundle_id, checked, patterns

MODEL = "qwen-3.8-27b"
ENDPOINT = "https://api.cerebras.ai/v1/chat/completions"
LIMIT = 32


class ServiceError(RuntimeError):
    pass


def api_key():
    from dotenv import dotenv_values

    value = os.environ.get("CEREBRAS_API_KEY")
    if not value:
        value = dotenv_values(release.ROOT / ".env", interpolate=False).get(
            "CEREBRAS_API_KEY"
        )
    if not value or any(ord(c) < 33 or ord(c) > 126 for c in value):
        raise ServiceError("Missing or invalid CEREBRAS_API_KEY")
    return value


def request(client, code, shape):
    payload = body(MODEL, code, shape)
    start = time.perf_counter()
    try:
        res = client.post(ENDPOINT, json=payload)
    except Exception:  # noqa: BLE001 - redact transport errors including authorization headers
        raise ServiceError("Network error. No automatic retry.") from None
    if res.status_code != 200:
        raise ServiceError(
            f"Provider returned HTTP {int(res.status_code)}. No automatic retry."
        )
    try:
        remote = res.json()
        choice = remote["choices"][0]
        if choice["finish_reason"] != "stop" or remote.get("model") != MODEL:
            raise ValueError("Unexpected completion")
        proposal = checked(json.loads(choice["message"]["content"]))
        usage = remote["usage"]
        row = {
            "query": digest(payload),
            "model": MODEL,
            "proposal": proposal,
            "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": usage["completion_tokens"],
            "elapsed_ms": int(1000 * (time.perf_counter() - start)),
        }
        validate(row, code, shape)
        return row
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        raise ServiceError(
            "Invalid or incomplete response. No raw content stored."
        ) from None


def validate(row, code, shape):
    fields = {
        "model",
        "query",
        "proposal",
        "prompt_tokens",
        "completion_tokens",
        "elapsed_ms",
    }
    if (
        not isinstance(row, dict)
        or set(row) != fields
        or row["model"] != MODEL
        or row["query"] != digest(body(MODEL, code, shape))
        or any(
            type(row[k]) is not int or row[k] < 0
            for k in ("prompt_tokens", "completion_tokens", "elapsed_ms")
        )
        or row["completion_tokens"] > 128
    ):
        raise ValueError("Invalid cache entry")
    checked(row["proposal"])


def location():
    return OUT / "prototypes" / bundle_id(MODEL)


def read_cache(root):
    if root.resolve() != root or root.is_symlink():
        raise ValueError("Unexpected cache path")
    replies = {}
    for pair in patterns():
        p = root / ("-".join(pair) + ".json")
        if p.is_symlink():
            raise ValueError("Unexpected entry path")
        if p.exists():
            data = json.loads(p.read_bytes())
            if set(data) != {"row", "sha256"} or data["sha256"] != digest(data["row"]):
                raise ValueError("Changed cache entry")
            validate(data["row"], *pair)
            replies[pair] = data["row"]
    return replies


def save(root, pair, row):
    validate(row, *pair)
    target = root / ("-".join(pair) + ".json")
    with NamedTemporaryFile(dir=root, mode="w", delete=False, encoding="utf8") as tmp:
        json.dump({"row": row, "sha256": digest(row)}, tmp, sort_keys=True)
        tmp.flush()
        os.fsync(tmp.fileno())
    Path(tmp.name).replace(target)


def usage(rows):
    return {
        "model": MODEL,
        "public_templates": len(patterns()),
        "completed": len(rows),
        "cached_input_tokens": sum(x["prompt_tokens"] for x in rows.values()),
        "cached_output_tokens": sum(x["completion_tokens"] for x in rows.values()),
        "api_ms": sum(x["elapsed_ms"] for x in rows.values()),
        "receipt": digest([rows[p] for p in patterns() if p in rows]),
    }


def populate(*, confirmed=False, limit=0):
    if (
        confirmed is not True
        or type(limit) is not int
        or not 1 <= limit <= LIMIT
        or len(patterns()) > LIMIT
    ):
        raise ValueError("Confirm external API and set an explicit request limit")
    from research.bpic841.study import ENGINE
    from v84.freeze import verify

    verify(ENGINE)
    root = location()
    if root.resolve() != root:
        raise ValueError("Unexpected cache path")
    root.mkdir(parents=True, exist_ok=True)
    lock = root / "request.lock"
    with lock.open("x", encoding="utf8") as f:
        f.write("One public-only request job")
    try:
        rows = read_cache(root)
        todo = [p for p in patterns() if p not in rows][:limit]
        if todo:
            import httpx

            with httpx.Client(
                timeout=30,
                follow_redirects=False,
                trust_env=False,
                headers={"Authorization": "Bearer " + api_key()},
            ) as client:
                for i, pair in enumerate(todo):
                    if i:
                        time.sleep(2.2)
                    row = request(client, *pair)
                    save(root, pair, row)
                    rows[pair] = row
                    print(
                        "Saved public pattern",
                        len(rows),
                        "/",
                        len(patterns()),
                        flush=True,
                    )
        result = usage(rows) | {"new_calls": len(todo)}
    finally:
        lock.unlink()
    return result
