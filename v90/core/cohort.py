"""The two cohorts: 125 dev cases, and real cases outside every set used or reserved so far.

`select` recreates the reserved list (D4, 512 cases) from identifiers alone and excludes it
before any event is read. Nothing in this repository opens the events of a reserved case.
"""

import hashlib
import io
import json
from pathlib import Path

import pandas as pd

from .graph import CASE, ROOT, key, sha

DEV = ROOT / "results/loan/qa_v2_dev/dev.parquet"
DEV_SHA = "f867c2b7575bb57ad6a88b4e11cb02df171429f6fa244c35928bb420c03a1a35"
DEV_CASES, RESERVED_CASES, ALL_CASES = 125, 512, 31509
EVENTS_SHA = "da4d608c212dba2d3a23b6d52adb5fc7c36f7b4fd37b7f690b6fe17aeec834c9"
ITEMS_SHA = "7ce20e50861874e15c796d2ee6d7650f6acc735ac8183fbe33402c8f11c4e0b2"
STAMP = Path(__file__).with_name("reserved.json")
STAMP_SHA = "357917c6565c132480f5ba6a70225f01b28ba40115d64e326351c8432539df10"
FOLDS = 5


def fold(cid: str) -> int:
    return int(hashlib.sha256(cid.encode()).hexdigest(), 16) % FOLDS


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def digest(path: Path) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _pinned(path: Path, expected: str, reason: str) -> object:
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    require(sha(data) == expected, reason)
    return json.loads(data)


def dev() -> dict[str, list]:
    """Raw dev cases, each event with its position in the file."""
    require(digest(DEV) == DEV_SHA, "Dev cohort changed")
    frame = pd.read_parquet(DEV).reset_index(drop=True)
    frame["_position"] = range(len(frame))
    logs = {
        str(c).strip(): part.to_dict("records") for c, part in frame.groupby(CASE, sort=False, observed=True)
    }
    require(len(logs) == DEV_CASES, "Dev cohort changed")
    return logs


def select(path: Path, public: Path, split: str, limit: int | None = None) -> tuple[pd.DataFrame, dict]:
    require(digest(path) == EVENTS_SHA, "Unexpected BPIC2017 source")
    stamp = _pinned(STAMP, STAMP_SHA, "Unexpected reserved commitment")
    items = _pinned(public, ITEMS_SHA, "Benchmark drift")
    # Only identifiers and split metadata, never benchmark classifications.
    published = {t["events"][0][CASE] for t in items}
    dev_cases = {
        t["events"][0][CASE]
        for t in items
        if t["dataset_split"] == "dev" and t["trace_origin"].startswith("BPIC2017_REAL")
    }
    population = set(pd.read_parquet(path, columns=[CASE])[CASE].astype(str))
    prior = set()
    for seed, n in (("art8-pilot-v1", 30), ("art8-holdout-v1", 100)):

        def priority(cid, seed=seed):
            return sha(json.dumps([seed, cid], ensure_ascii=False).encode()), cid

        prior.update(sorted(population - prior, key=priority)[:n])
    exclude = published | prior | dev_cases
    require(key(sorted(exclude)) == stamp["exclusion_digest"], "Exclusions differ")
    reserved = sorted(population - exclude, key=lambda cid: key(stamp["seed"], cid))[: stamp["size"]]
    require(
        key(reserved) == stamp["ids_digest"] and len(reserved) == RESERVED_CASES,
        "Reserved identifiers differ",
    )
    require(len(dev_cases) == DEV_CASES and len(population) == ALL_CASES, "Invalid cohorts")
    groups = {"dev": dev_cases, "external": population - exclude - set(reserved)}
    selected = sorted(groups[split], key=lambda c: key("v60-eval", c))
    if limit is not None:
        require(limit > 0, "Expected positive limit")
        selected = selected[:limit]
    require(not set(selected).intersection(reserved), "Reserved overlap")
    frame = pd.read_parquet(path, filters=[(CASE, "in", sorted(selected))])
    require(set(frame[CASE]) == set(selected) and digest(path) == EVENTS_SHA, "Selection drift")
    if split == "dev" and len(selected) == DEV_CASES:
        buf = io.BytesIO()
        frame.to_parquet(buf, index=False)
        require(sha(buf.getvalue()) == DEV_SHA, "Dev parquet differs")
    return frame, {
        "split": split,
        "cases": len(selected),
        "events": len(frame),
        "selection": key(selected),
        "source_sha256": EVENTS_SHA,
        "reserved_excluded": len(reserved),
        "reserved_verified": True,
        "public_and_review_excluded": len(exclude & population) if split == "external" else 0,
    }
