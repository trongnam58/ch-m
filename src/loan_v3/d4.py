"""Matched development and reserved challenges. Only the explicit heldout path reads exclusions."""

from collections import Counter
from copy import deepcopy
from itertools import product
from math import isfinite

import pandas as pd

from scripts import loan_benchmark as v2
from src.loan_v3.common import (
    CONFIG,
    ROOT,
    check_sha,
    digest,
    dump,
    fresh,
    key,
    lines,
    read,
    verify,
    write_rows,
)

CASE = "case:concept:name"
ACT = "concept:name"
TIME = "time:timestamp"
LIFE = "lifecycle:transition"
CREATE = "O_Create Offer"
ACCEPT = "O_Accepted"
RETURN = "O_Returned"
DEV_LOG = ROOT / "results/loan/qa_v2_dev/dev.parquet"
FILES = ("blind.jsonl", "reference.jsonl", "design.json")
SEED = CONFIG["seed"]


def clean(v):
    return str(v).strip() if pd.notna(v) and str(v).strip() else None


def record(a, t, eid, offer=None, score=None, lifecycle="complete"):
    return {
        "activity": a,
        "time": t,
        "lifecycle": lifecycle,
        "offer_id": offer,
        "event_id": eid,
        "score": score,
    }


def extract(table):
    """Take the first completed acceptance. Use no post-anchor state or prebuilt graph."""
    table = table.sort_values(TIME, kind="stable")
    events = []
    for a, t, lc, oid, eid, s in table[
        [ACT, TIME, LIFE, "OfferID", "EventID", "CreditScore"]
    ].itertuples(index=False, name=None):
        lc = (clean(lc) or "").lower()
        if pd.isna(t):
            continue
        stamp = pd.Timestamp(t).tz_convert("UTC").isoformat()
        owner = clean(oid) if str(a).startswith("O_") else None
        events.append(
            record(a, stamp, clean(eid), owner, clean(s) if a == CREATE else None, lc)
        )
        if a == ACCEPT and lc == "complete":
            if not clean(eid):
                return "no_acceptance_event_id"
            if not owner:
                return "no_accepted_owner"
            matches = [
                (i, e)
                for i, e in enumerate(events)
                if e["activity"] == CREATE
                and e["lifecycle"] == "complete"
                and owner in (e["event_id"], e["offer_id"])
            ]
            if len(matches) != 1:
                return "creation_not_unique"
            pos, c = matches[0]
            if c["event_id"] != owner or c["offer_id"] not in (None, owner):
                return "identity_ambiguous"
            if pd.Timestamp(c["time"]) >= pd.Timestamp(stamp):
                return "creation_not_earlier"
            try:
                score = float(c["score"])
            except (ValueError, TypeError):
                return "invalid_score"
            if not isfinite(score) or score < 0:
                return "invalid_score"
            return events, pos, owner
    return "no_complete_dated_acceptance"


def perturb(events, pos, owner, split):
    original = events[pos]
    fake = key("additional", owner, original["time"])
    opposite = (
        "0.0" if float(original["score"]) else str(float(300 + int(fake[:8], 16) % 551))
    )
    # Sample a plausible earlier creation and return without a fixed lag to the true creation.
    cutoff = pd.Timestamp(events[-1]["time"])
    start = pd.Timestamp(events[0]["time"])
    width = max(1, (cutoff - start).value // 1_000_000)
    offset = int(fake[8:24], 16) % max(1, width - 1)
    when = (start + pd.Timedelta(offset, unit="ms")).isoformat()
    returned = (
        start
        + pd.Timedelta(offset + int(fake[24:44], 16) % (width - offset), unit="ms")
    ).isoformat()
    alternate = record(CREATE, when, fake, None, opposite)
    noise = record("A_Concept", events[0]["time"], key("note", fake))
    for name in CONFIG["scenarios"]:
        if name == "G9":
            continue
        if name in CONFIG["specificity_controls"]:
            for off_target in (False, True):
                rows = deepcopy(events)
                rival = alternate.copy()
                target = rival if off_target else rows[pos]
                rows.insert(-1, rival)
                rows.insert(-1, record("O_Created", when, key("created", fake), fake))
                if name == "G4":
                    target["offer_id"] = key("clash", fake)
                elif name == "G5":
                    target["time"] = None
                elif name == "G6":
                    rows.insert(
                        -1,
                        dict(
                            target, score=original["score"] if off_target else opposite
                        ),
                    )
                elif name == "G10":
                    target["score"] = None
                    if split == "heldout_test":
                        target["time"] = None
                yield name, rows, off_target
                if name != "G10":
                    yield "G9", [noise, *rows], off_target
            continue
        rows = deepcopy(events)
        anchor = rows[-1]
        if name in ("G2", "G3", "G7"):
            anchor["offer_id"] = None
        if name == "G3":
            rows = [
                e for e in rows if e["activity"] != RETURN or e["offer_id"] != owner
            ]
        elif name == "G7":
            rows.insert(pos, alternate)
            rows.insert(-1, record(RETURN, returned, key("return", fake), fake))
        elif name == "G8":
            rows = rows[:-1]
        yield name, rows, False
        if name != "G10":
            # Pair every status with equally irrelevant noise.
            yield "G9", [noise, *rows], False


def project(rows, salt):
    # Alias all IDs anew per query while retaining raw equality. No historical edges.
    def alias(value):
        return key(salt, value)[:24] if value else None

    out = [
        dict(row, offer_id=alias(row["offer_id"]), event_id=alias(row["event_id"]))
        for row in rows
    ]
    # The old physical row position must not reveal the time of a masked event.
    out.sort(
        key=lambda r: (
            r["time"] is None,
            pd.Timestamp(r["time"]).value if r["time"] else 0,
        )
    )
    return out, alias


def canonical(events):
    """Ignore pseudonyms and source IDs when detecting identical observations."""
    ids = {}

    def rename(x):
        if x is None:
            return None
        return ids.setdefault(x, len(ids))

    return key(
        [
            dict(e, event_id=rename(e["event_id"]), offer_id=rename(e["offer_id"]))
            for e in events
        ]
    )


def oracle(
    name, base, source, alias, owner, group, uid, paired, split, visible, off_target
):
    """Intervention truth specified independently of graph code and matcher output."""
    op = "G1" if off_target else base if name == "G9" else name
    score = float(source["score"])
    label = "POSITIVE" if score > 0 else "ZERO"
    reference = {
        "G1": (label, []),
        "G2": ("INSUFFICIENT", ["identity"]),
        "G3": ("INSUFFICIENT", ["identity"]),
        "G4": ("CONFLICT", ["conflicting_owner"]),
        "G5": ("INSUFFICIENT", ["time"]),
        "G6": ("CONFLICT", ["conflicting_score"]),
        "G7": ("INSUFFICIENT", ["identity"]),
        "G8": ("NOT_ACTIVATED", []),
        "G10": (
            "INSUFFICIENT",
            ["score", "time"] if split == "heldout_test" else ["score"],
        ),
    }
    status, needs = reference[op]
    # Specification enumerates acceptable document combinations, independently of the minimizer.
    minimal = (
        [
            sorted({x for docs in combo for x in docs})
            for combo in product(*(CONFIG["requirements"][k] for k in needs))
        ]
        if needs
        else []
    )
    known = op not in {"G2", "G3", "G4", "G7", "G8"}
    actual = alias(owner)
    pool = {
        e["event_id"]
        for e in visible
        if e["activity"] == CREATE and e["lifecycle"] == "complete" and e["event_id"]
    }
    owners = sorted(pool) if op in {"G2", "G3", "G7"} else [actual]
    result = {
        "uid": uid,
        "group": group,
        "scenario": name,
        "status": status,
        "owner": actual,
        "owners": owners,
        "identifiable": known,
        "available": op not in {"G8", "G4"} and actual in pool,
        "multi": len(pool) > 1,
        "minimal": minimal,
    }
    if base in CONFIG["specificity_controls"]:
        result["off_target"] = off_target
    if paired:
        result["paired_uid"] = paired
    if op == "G7":
        # Two separate hidden histories yield the very same visible query.
        # Only one instance is published. The alternative is not a second label.
        alt = alias(key("additional", owner, source["time"]))
        if alt not in pool or actual == alt:
            raise ValueError("Invalid pair of latent histories")
        result["worlds"] = [
            {"latent_owner": k, "observed_sha256": uid} for k in sorted((actual, alt))
        ]
    return result


def build(frame, split, excluded=(), limit=None):
    if split not in ("dev", "heldout_test"):
        raise ValueError("Invalid split")
    ids = frame[CASE]
    if ids.isna().any() or ids.astype(str).str.strip().eq("").any():
        raise ValueError("Missing application id")
    groups = frame.groupby(CASE, sort=False, observed=True)
    ordered = sorted(
        set(groups.groups) - set(excluded), key=lambda c: key(SEED, str(c))
    )
    seen = set()
    counts = Counter()
    data = []
    cases = 0
    for case in ordered:
        value = extract(groups.get_group(case))
        if isinstance(value, str):
            counts[value] += 1
            continue
        events, pos, owner = value
        group = key("application", SEED, str(case))
        base = parent = None
        for name, mut, off_target in perturb(events, pos, owner, split):
            if name != "G9":
                base, parent = name, None
            elif not parent:
                continue
            rows, alias = project(mut, key(SEED, group, base, name, off_target))
            fingerprint = canonical(rows)
            if fingerprint in seen:
                counts["duplicate_observation"] += 1
                continue
            seen.add(fingerprint)
            uid = key("query", rows)
            gold = oracle(
                name,
                base,
                events[pos],
                alias,
                owner,
                group,
                uid,
                parent,
                split,
                rows,
                off_target,
            )
            if name != "G9":
                parent = uid
            data.append(({"uid": uid, "events": rows}, gold))
        cases += 1
        if limit and cases >= limit:
            break
    if not data or (limit and cases < limit):
        raise ValueError("Insufficient eligible applications for D4")
    data.sort(key=lambda pair: key("blind", pair[0]["uid"]))
    blind, gold = map(list, zip(*data, strict=True))
    design = {
        "split": split,
        "source_applications": len(groups),
        "eligible_pool_before_screen": len(ordered),
        "applications": len({g["group"] for g in gold}),
        "items": len(data),
        "scenarios": dict(Counter(g["scenario"] for g in gold)),
        "screened_out_or_merged": dict(counts),
    }
    return blind, gold, design


# Prior sampling digests recorded in docs/BPIC2017_ART8_PILOT.md before D4 existed.
REVIEW_PROTOCOLS = {
    "47bd06e61c0c883c3437e21292d2085dd7740ffdf7bc68a73d68bf09e60f542e": (
        "art8-pilot-v1",
        30,
    ),
    "2fbf85b613cd5d3512789cec4aea357441988386508e6d192aa669a82efb9760": (
        "art8-holdout-v1",
        100,
    ),
}


def review_exclusions(packets):
    """Only sampling metadata is required. Never open reviewer labels or case evidence."""
    if len(packets) != len(REVIEW_PROTOCOLS) or {digest(p) for p in packets} != set(
        REVIEW_PROTOCOLS
    ):
        raise ValueError("Need the two originally pinned review protocols")
    excluded = set()
    for path in packets:
        seed, size = REVIEW_PROTOCOLS[digest(path)]
        meta = read(path)
        selected = set(meta["selected_case_ids"])
        if (
            meta["events_sha256"] != CONFIG["official_sha256"]
            or meta["seed"] != seed
            or len(selected) != size
            or len(meta["selected_case_ids"]) != size
            or selected & excluded
        ):
            raise ValueError("Review sample metadata differs or overlaps")
        excluded.update(selected)
    return excluded


def source_exclusions(packets):
    """Used exclusively by the explicitly requested reserved-data command."""
    previous = review_exclusions(packets)
    locked = v2.check_lock()
    excluded = set()
    for split in ("dev", "heldout_test"):
        name = split + ".workflow_gold.jsonl"
        path = check_sha(v2.DEFAULT_BUNDLE / name, locked["bundle_sha256"][name])
        excluded.update(g["case_id"] for g in lines(path))
    return excluded | previous


def prepare(folder, split, log, packets=(), dev_folder=None):
    check_sha(log, CONFIG["dev_sha256" if split == "dev" else "official_sha256"])
    excluded = set()
    if split == "heldout_test":
        if not dev_folder:
            raise ValueError("Missing development comparison")
        excluded = source_exclusions(packets)
    elif packets:
        raise ValueError("No external protocols on dev")
    frame = pd.read_parquet(
        log, columns=[CASE, ACT, TIME, LIFE, "EventID", "OfferID", "CreditScore"]
    )
    blind, gold, design = build(
        frame,
        split,
        excluded,
        CONFIG["official_applications"] if split == "heldout_test" else None,
    )
    if split == "heldout_test":
        dev, devlabels, _ = load(dev_folder, "dev")
        if {g["group"] for g in gold} & {g["group"] for g in devlabels} or {
            canonical(r["events"]) for r in dev
        } & {canonical(r["events"]) for r in blind}:
            raise ValueError("Cross-split overlap in applications or queries")
    design.update(
        source_sha256=digest(log), exclusion_sha256=sorted(digest(p) for p in packets)
    )
    from src.loan_v3.common import seal

    with fresh(folder) as dest:
        write_rows(dest / "blind.jsonl", blind)
        write_rows(dest / "reference.jsonl", sorted(gold, key=lambda r: r["uid"]))
        dump(dest / "design.json", design)
        seal(dest, "d4", split=split)
    return design


def load(folder, split):
    meta = verify(folder, "d4", FILES)
    design = read(folder / "design.json")
    if meta.get("split") != split or design["split"] != split:
        raise ValueError("D4 split mismatch")
    blind = lines(folder / "blind.jsonl")
    gold = lines(folder / "reference.jsonl")
    keys = {r["uid"] for r in blind}
    if (
        not keys
        or len(blind) != len(keys)
        or len(gold) != len(keys)
        or {g["uid"] for g in gold} != keys
        or design["items"] != len(keys)
        or len({canonical(r["events"]) for r in blind}) != len(keys)
        or any(
            set(r) != {"uid", "events"}
            or key("query", r["events"]) != r["uid"]
            or any(set(e) != set(CONFIG["visible"]) for e in r["events"])
            for r in blind
        )
    ):
        raise ValueError("Non-blind, duplicated or damaged D4 queries")
    return blind, gold, design
