"""Recreate the reserved commitment from identifiers only, before selecting events."""
import io
import json
from pathlib import Path

import pandas as pd

from scripts.fetch_loan_benchmark import FILES
from src.loan_v3.common import digest
from v5.graph import CASE, DEV_SHA, RESERVED, ROOT, key, sha
from v55.release import LOCK, sources

PIN = "aba1e923263c94f9ed169a0556355aba56dceca798269269f2410c2f1f9b7fc8"
STAMP = "357917c6565c132480f5ba6a70225f01b28ba40115d64e326351c8432539df10"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def select(path, public, split, limit=None):
    lock = LOCK.read_bytes()
    require(sha(lock.replace(b"\r\n", b"\n")) == PIN and
            sources() == json.loads(lock), "v5.5 source drift")
    require(digest(path) == RESERVED, "Unexpected BPIC2017 source")
    stamp_file = ROOT / "V4.0.1-cohort.json"
    require(sha(stamp_file.read_bytes().replace(b"\r\n", b"\n")) == STAMP,
            "Unexpected reserved commitment")
    stamp = json.loads(stamp_file.read_bytes())
    items = Path(public).read_bytes().replace(b"\r\n", b"\n")
    require(sha(items) == FILES["data/processed/benchmark_items.json"], "Benchmark drift")
    items = json.loads(items)
    # Only identifiers and split metadata, never benchmark classifications.
    published = {t["events"][0][CASE] for t in items}
    dev = {t["events"][0][CASE] for t in items if t["dataset_split"] == "dev"
           and t["trace_origin"].startswith("BPIC2017_REAL")}
    population = set(pd.read_parquet(path, columns=[CASE])[CASE].astype(str))
    prior = set()
    for seed, n in (("art8-pilot-v1", 30), ("art8-holdout-v1", 100)):
        def priority(cid, seed=seed):
            return sha(json.dumps([seed, cid], ensure_ascii=False).encode()), cid
        prior.update(sorted(population - prior, key=priority)[:n])
    exclude = published | prior | dev
    require(key(sorted(exclude)) == stamp["exclusion_digest"], "Exclusions differ")
    reserved = sorted(population - exclude, key=lambda cid: key(stamp["seed"], cid))[:stamp["size"]]
    require(key(reserved) == stamp["ids_digest"] and len(reserved) == 512,
            "Reserved identifiers differ")
    require(len(dev) == 125 and len(population) == 31509, "Invalid cohorts")
    groups = {"dev": dev, "external": population - exclude - set(reserved)}
    selected = sorted(groups[split], key=lambda c: key("v60-eval", c))
    if limit is not None:
        require(limit > 0, "Expected positive limit")
        selected = selected[:limit]
    require(not set(selected).intersection(reserved), "Reserved overlap")
    frame = pd.read_parquet(path, filters=[(CASE, "in", sorted(selected))])
    require(set(frame[CASE]) == set(selected) and digest(path) == RESERVED, "Selection drift")
    if split == "dev" and len(selected) == 125:
        buf = io.BytesIO()
        frame.to_parquet(buf, index=False)
        require(sha(buf.getvalue()) == DEV_SHA, "Dev parquet differs from v5.5")
    return frame, dict(split=split, cases=len(selected), events=len(frame),
                       selection=key(selected), source_sha256=RESERVED, baseline_lock=PIN,
                       reserved_excluded=len(reserved), reserved_verified=True,
                       public_and_review_excluded=len(exclude & population) if split=="external" else 0)


def logs(frame):
    for _, part in frame.groupby(CASE, sort=False, observed=True):
        yield part.to_dict("records")
