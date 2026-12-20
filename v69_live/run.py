"""A fresh completion for every row, with an append-only journal and resumable IDs."""
import json
import random
import sys
import time

from . import OUT, SOURCE, MODEL, ROOT
from .graph import packet
from .transport import request, session, credentials, encode, sha, append, utc

PIN = "07a21e5cbde19eee541b42bd454052d264dc7925c4d8ca4731ea8ea9efdc69d7"
RUN = OUT / "run01"
JOURNAL = RUN / "calls.jsonl"
REQUESTS = RUN / "requests.jsonl"


def inputs():
    raw = SOURCE.read_bytes()
    if sha(raw) != PIN:
        raise ValueError("Wrong data")
    triples = [(q["events"], q["rule_id"], q["retrieved_chunk"]) for q in json.loads(raw)]
    if len(triples) != 300 or sum(len(t[0]) for t in triples) != 11628:
        raise ValueError("Data count mismatch")
    return triples


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def prepare():
    RUN.mkdir(parents=True, exist_ok=True)
    rows = list(range(1, 301))
    random.Random(690300).shuffle(rows)
    packets = {i: packet(*q) for i, q in enumerate(inputs(), 1)}
    data = "".join(encode(dict(row=i, payload=packets[i], sha256=sha(encode(packets[i]).encode()))) + "\n"
                   for i in rows)
    if REQUESTS.exists():
        if data != REQUESTS.read_text(encoding="utf-8"):
            raise RuntimeError("Frozen requests differ")
    else:
        with REQUESTS.open("x", encoding="utf8", newline="\n") as f:
            f.write(data)
    return packets, rows


def run():
    if (RUN / "batch_requests.jsonl").exists():
        raise RuntimeError("Use the frozen v69_live.batches continuation to avoid duplicate charges")
    # Refuse all data sources other than the frozen benchmark and the public KG.
    def restrict(event, args):
        if event == "open" and isinstance(args[0], str):
            from pathlib import Path
            p = Path(args[0]).resolve()
            if ROOT / "research" in p.parents or p.suffix.lower() in (".xes", ".parquet"):
                raise RuntimeError("Unexpected stored result or log")
            if (ROOT / "data" in p.parents and p not in
                    (SOURCE, ROOT / "data/processed/loan_policy_2008_48.json")):
                raise RuntimeError("Unexpected input")
    sys.addaudithook(restrict)
    packets, order = prepare()
    history = records(JOURNAL)
    done = set()
    for x in history:
        if x["phase"] == "end" and x["status"] == 200:
            done.add(x["rows"][0])
    if len(done) == len(order):
        print("Already finished, no repeat billing.")
        return
    key = credentials()[0]
    interval = 1.05
    with session() as client:
        for i in order:
            if i in done:
                continue
            start = time.monotonic()
            for trial in range(1, 5):
                meta, _ = request(client, key, 1, JOURNAL, packets[i], (i,), trial)
                status = meta["status"]
                h = meta.get("headers", {})
                if status == 200:
                    done.add(i)
                    if len(done) == 1 or len(done) % 10 == 0:
                        print("received", len(done), "row", i, "id", meta.get("response_id"),
                              "tokens", meta.get("usage", {}).get("total_tokens"),
                              "headers", h if len(done) == 1 else "", flush=True)
                    try:
                        rpm = int(h.get("x-ratelimit-limit-requests-minute", 0))
                        tpm = int(h.get("x-ratelimit-limit-tokens-minute", 0))
                        if rpm or tpm:
                            interval = max(0.35, 62 / rpm if rpm else 0, 62 * 850 / tpm if tpm else 0)
                    except (ValueError, TypeError):
                        pass
                    break
                print("HTTP", status, "row", i, "trial", trial,
                      meta.get("exception", meta.get("error_code", "")), flush=True)
                if status not in (429, 408, 500, 502, 503, 504, None):
                    raise SystemExit("Non-retryable API failure. Inspect sanitized journal.")
                if trial == 4:
                    raise SystemExit("Stop after four attempts. Resume from journal.")
                delay = h.get("retry-after", "")
                delay = float(delay) if delay.replace(".", "", 1).isdigit() else (20 * trial if status == 429 else 3 * trial)
                if delay > 180:
                    raise SystemExit("Long retry interval, inspect rate limits")
                time.sleep(max(2, delay + 1))
            if len(done) < len(order):
                time.sleep(max(0, interval - (time.monotonic() - start)))
    print("Completed", len(done), "at", utc(), flush=True)


if __name__ == "__main__":
    run()
