"""Trusted local join to the dev cohort. Read only the 24 published references."""

import math
import re
from collections import Counter

from . import intake
from .intake import digest, require

SOURCE = "f867c2b7575bb57ad6a88b4e11cb02df171429f6fa244c35928bb420c03a1a35"
SHEET = "cebbb73f0d1fe9d51303c651451a650a9ed81df9850266abbfae5eb6f4413c2f"
PRIVATE_FIELDS = {"status", "internal_proofs", "kind", "proofs"}


def design():
    raw = intake.REAL.read_bytes()
    require(digest(raw) == SHEET, "Mẫu BPIC đã thay đổi")
    # Metadata come from the original, never from the respondent's rights.
    src = raw.decode("utf-8-sig")
    meta = {}
    refs = dict(re.findall(r"\b(H\d\d) ([a-f0-9]{16})\b", src))
    for item, rule, role, count, total, block in re.findall(
        r"^(H\d\d)  \|  (R\d\d)  \|  (.+?)  \|  (\d+)/(\d+) [^\n]+\n((?:  E\d+ .+\n)+)",
        src,
        re.MULTILINE,
    ):
        markers = dict(re.findall(r"^  (E\d+) \[([+-])\]", block, re.MULTILINE))
        require(len(markers) == int(count), item)
        frozen = {
            "item": item,
            "ref": refs[item],
            "rule": rule,
            "recipient": role,
            "allowed_shown_ids": sorted(k for k, v in markers.items() if v == "+"),
        }
        meta[item] = (frozen, set(markers), int(total))
    require(len(meta) == len(set(refs.values())) == 24, "Missing or repeated locator")
    return meta


def link_inputs():
    """Rebuild the reversible mapping in memory. Never export the raw log."""
    from v52.release import load

    logs, stamp = load("dev", False)
    require(stamp["source"] == SOURCE, "Unexpected dev input")
    keys = {digest(("BPIC84-REAL-01|" + k).encode())[:16]: k for k in logs}
    require(len(keys) == len(logs) == 125, "Non-unique case locator")
    for item, (meta, shown, total) in design().items():
        cid = keys[meta["ref"]]
        rows = logs[cid]
        ordered = sorted(rows, key=lambda e: (e["time:timestamp"], e["_position"]))
        mapping = {f"E{j:02d}": e["EventID"] for j, e in enumerate(ordered, 1)}
        require(
            len(rows) == len(set(mapping.values())) == total
            and shown <= mapping.keys(),
            item,
        )
        yield meta, rows, mapping, shown


def bind(record, meta, rows, mapping, shown):
    from v60.policy import Grant
    from v84.service import Audience, Scenario

    require(
        set(record) == set(meta) | PRIVATE_FIELDS
        and all(record[k] == v for k, v in meta.items()),
        "BPIC case, role or event authorization mismatch",
    )
    code = meta["rule"]
    role = meta["recipient"]
    reviewer = role == "Người đối soát"
    acted = role == "Kiểm toán viên đã xử lý hồ sơ này"
    require(
        reviewer or acted or role == "Kiểm toán viên độc lập", "Unknown simulated role"
    )
    allowed = frozenset(mapping[k] for k in meta["allowed_shown_ids"])
    grant = Grant(
        rows[0]["case:concept:name"],
        "reviewer" if reviewer else "auditor",
        "reconcile" if reviewer else "audit",
        True,
        False,
        acted,
        allowed,
    )
    rules = frozenset([code])
    audience = Audience(
        "sim_" + meta["item"],
        grant,
        "permitted",
        rules,
        frozenset() if reviewer else rules,
    )
    label = {k: record[k] for k in PRIVATE_FIELDS}
    for field in ("proofs", "internal_proofs"):
        require(all(set(p) <= shown for p in record[field]), "Unshown event cited")
        label[field] = [[mapping[e] for e in p] for p in record[field]]
    label["minimum"] = len(label["proofs"][0]) if label["proofs"] else None
    return audience, Scenario(rows), label


def observation(rows, rule):
    """Secondary closed-record diagnostic, never used for public release."""
    if rule == "R20":
        amounts = [
            e.get("case:RequestedAmount")
            for e in rows
            if e["concept:name"] == "A_Create Application"
        ]
        if (
            len(amounts) != 1
            or type(amounts[0]) not in (float, int)
            or not math.isfinite(amounts[0])
        ):
            return "UNKNOWN"
        return "SATISFIED" if amounts[0] > 0 else "VIOLATION"
    if rule != "R15":
        return None
    from datetime import timedelta

    def events(act):
        return [e for e in rows if e["concept:name"] == act]

    cancels = events("A_Cancelled")
    if not cancels:
        return "INACTIVE"
    creates = events("O_Create Offer")
    sent = events("O_Sent (mail and online)")
    t = "time:timestamp"
    if any(e.get(t) is None for e in creates + sent + cancels):
        return "UNKNOWN"
    if not sent or any(
        sum(o["EventID"] == s.get("OfferID") and o[t] < s[t] for o in creates) != 1
        for s in sent
    ):
        return "UNKNOWN"
    for cancel in cancels:
        gaps = [cancel[t] - s[t] for s in sent if s[t] < cancel[t]]
        if not gaps:
            return "UNKNOWN"
        if min(gaps) > timedelta(days=14):
            return "VIOLATION"
    return "SATISFIED"


def score(records):
    """No imputed legal judgments. Internal proof equality uses all minimum sets."""
    from v84.grading import grade_family

    lookup = {r["item"]: r for r in records}
    require(
        len(lookup) == len(records) == 24 and lookup.keys() == design().keys(),
        "Incomplete BPIC labels",
    )
    stats = Counter(scope_assessed=0)
    detail = []
    for meta, rows, mapping, shown in link_inputs():
        item = meta["item"]
        rule = meta["rule"]
        aud, world, expected = bind(lookup[item], meta, rows, mapping, shown)
        counts, observations = grade_family(
            aud, [world], [(rule, "explain")], [[expected]], has_scope=False
        )
        stats.update(counts)
        result = observations[0]
        secondary = observation(rows, rule)
        if secondary is not None:
            stats["recorded_assessed"] += 1
            stats["recorded_agreed"] += int(secondary == expected["status"])
        detail.append({"item": item, **result, "recorded_check": secondary})
    return {"summary": dict(stats), "detail": detail}
