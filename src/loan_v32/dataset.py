"""One blinded query per application. Rebuild private truth from pinned source bytes."""

from collections import Counter
from decimal import Decimal

import pandas as pd

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import clean, timestamp

from .evidence import is_anchor, normalize


def extract(frame):
    rows = []
    for a, t, lc, oid, eid, s in frame[
        [d4.ACT, d4.TIME, d4.LIFE, "OfferID", "EventID", "CreditScore"]
    ].itertuples(index=False, name=None):
        when = pd.Timestamp(t).tz_convert("UTC").isoformat() if pd.notna(t) else None
        row = normalize(
            d4.record(
                a,
                when,
                eid,
                oid if a.startswith("O_") else None,
                s if a == d4.CREATE else None,
                lc,
            )
        )
        rows.append(row)
    candidates = [
        r for r in rows if is_anchor(r) and r["time"] and r["lifecycle"] == "complete"
    ]
    if not candidates:
        return "no_complete_dated_acceptance"
    a = min(candidates, key=lambda r: timestamp(r["time"]))
    stop = timestamp(a["time"])
    prefix = [e for e in rows if not e["time"] or timestamp(e["time"]) <= stop]
    if sum(is_anchor(r) for r in prefix) != 1:
        return "ambiguous_acceptance"
    if not a["event_id"] or not a["offer_id"]:
        return "missing_identity"
    if any(not r["time"] and r["activity"].startswith("O_") for r in prefix):
        return "undated_offer_event"
    # The benchmark only tests completed offer records. Do not publish their start copies.
    prefix = [
        r
        for r in prefix
        if r["time"]
        and not (
            r["activity"] in (d4.CREATE, d4.ACCEPT)
            and r["lifecycle"] not in ("", "complete")
        )
    ]
    creates = [
        r
        for r in prefix
        if r["activity"] == d4.CREATE and r["lifecycle"] in ("", "complete")
    ]
    ids = [e["event_id"] for e in creates]
    if (
        len(ids) != len(set(ids))
        or a["event_id"] in ids
        or a["event_id"] == a["offer_id"]
        or any(r is not a and r["event_id"] == a["event_id"] for r in prefix)
        or any(
            not e["event_id"]
            or not e["lifecycle"]
            or e["offer_id"] not in (None, e["event_id"])
            for e in creates
        )
    ):
        return "ambiguous_creation"
    match = [r for r in creates if r["event_id"] == a["offer_id"]]
    if (
        len(match) != 1
        or timestamp(match[0]["time"]) >= stop
        or match[0]["score"] is None
    ):
        return "missing_or_invalid_creation"
    prefix.sort(
        key=lambda e: (
            timestamp(e["time"]),
            e["activity"],
            e["event_id"] or "",
            common.encode(e),
        )
    )
    return prefix, a["offer_id"], match[0]["score"]


def blind(events):
    """Build an allowlisted view. Never copy scores, raw IDs, or derived metadata."""
    anchors = {e["event_id"] for e in events if is_anchor(e) and e["event_id"]}
    return [
        d4.record(
            e["activity"],
            e["time"],
            e["event_id"],
            None
            if e["activity"] == d4.ACCEPT or e["event_id"] in anchors
            else e["offer_id"],
            None,
            e["lifecycle"],
        )
        for e in events
    ]


def build(frame, excluded=(), limit=None, prior=()):
    if any(not clean(k) for k in frame[d4.CASE].unique()):
        raise ValueError("Missing application ID")
    groups = frame.groupby(d4.CASE, sort=False, observed=True)
    seen = set(prior)
    rejected = Counter()
    selected = []
    # Reuse v3.1 sampling and alias salts for paired comparison across releases.
    for case in sorted(
        set(groups.groups) - set(excluded),
        key=lambda k: common.key("v31", d4.SEED, str(k)),
    ):
        result = extract(groups.get_group(case))
        if isinstance(result, str):
            rejected[result] += 1
            continue
        events, owner, score = result
        group = common.key("v31", str(case))
        source, alias = d4.project(events, group)
        view = blind(source)
        fingerprint = d4.canonical(view)
        if fingerprint in seen:
            rejected["duplicate_or_overlap"] += 1
            continue
        seen.add(fingerprint)
        selected.append(
            {
                "group": group,
                "events": source,
                "owner": alias(owner),
                "status": "POSITIVE" if Decimal(score) > 0 else "ZERO",
            }
        )
        if limit and len(selected) == limit:
            break
    if not selected or (limit and len(selected) < limit):
        raise ValueError("Insufficient eligible applications after deduplication")
    return selected, {
        "population": len(groups),
        "excluded": len(set(groups.groups) & set(excluded)),
        "screened_out": dict(rejected),
        "applications": len(selected),
        "screened": len(selected) + rejected.total(),
    }


def cohort(path, split, packets):
    if split not in ("dev", "heldout_test"):
        raise ValueError("Unknown cohort")
    dev = split == "dev"
    if dev and packets:
        raise ValueError("No exclusions on dev")
    pin = common.CONFIG["dev_sha256" if dev else "official_sha256"]
    common.check_sha(path, pin)
    excluded = set()
    prior = set()
    if not dev:
        excluded = d4.source_exclusions(packets)
        prior = {
            d4.canonical(blind(r["events"])) for r in cohort(d4.DEV_LOG, "dev", [])[0]
        }
    frame = pd.read_parquet(
        path,
        columns=[
            d4.CASE,
            d4.ACT,
            d4.TIME,
            d4.LIFE,
            "OfferID",
            "EventID",
            "CreditScore",
        ],
    )
    common.check_sha(path, pin)
    items, design = build(
        frame, excluded, None if dev else common.CONFIG["official_applications"], prior
    )
    design.update(
        split=split,
        source_sha256=pin,
        exclusion_sha256=sorted(common.digest(p) for p in packets),
        private_reference_sha256=common.key(items),
    )
    return items, design
