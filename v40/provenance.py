"""Per-export receipts and byte-independent evidence references."""

import math
import re
from datetime import datetime

import pandas as pd

from src.loan_v3 import common as c
from src.loan_v3 import d4
from v38 import model as m

from . import VERSION


def value(x):
    if not pd.api.types.is_scalar(x):
        raise ValueError("Nested event field")
    if pd.isna(x):
        return None
    if isinstance(x, (pd.Timestamp, datetime)):
        return x.isoformat()
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError("Nonfinite event attribute")
    return x


def fingerprint(row):
    return c.key({k: value(x) for k, x in row.items() if k != "_position"})


def trace(rows):
    """Bind the multiset, not the Parquet offsets. Never resolve time ties."""
    return c.key(sorted(fingerprint(r) for r in rows))


def receipt(logs, export_id, source, coverage_ref=None):
    if not export_id.strip() or not logs:
        raise ValueError("Need a named export")
    if coverage_ref is not None and not coverage_ref.strip():
        raise ValueError("Missing independent coverage reference")
    return {
        "kind": "export-v40",
        "source": source,
        "export": export_id,
        "coverage_ref": coverage_ref,
        "cases": {c.key(cid): trace(rows) for cid, rows in logs.items()},
    }


def load_receipt(path, sha):
    if path is None and sha is None:
        return None
    if not path or not sha:
        raise ValueError("Provide the receipt and its independent digest")
    data = c.read(c.check_sha(path, sha))
    if (
        set(data) != {"kind", "source", "export", "cases", "coverage_ref"}
        or data["kind"] != "export-v40"
        or (
            data["coverage_ref"] is not None
            and (
                not isinstance(data["coverage_ref"], str)
                or not data["coverage_ref"].strip()
            )
        )
        or not isinstance(data["export"], str)
        or not data["export"].strip()
        or not isinstance(data["cases"], dict)
        or not data["cases"]
        or not all(
            isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)
            for x in (data["source"], *data["cases"], *data["cases"].values())
        )
    ):
        raise ValueError("Invalid export manifest")
    return data


def match(cid, rows, manifest):
    if manifest is None:
        return "unavailable"
    expected = manifest["cases"].get(c.key(cid))
    if expected is None:
        return "unlisted"
    if expected != trace(rows):
        return "mismatch"
    return "attested" if manifest.get("coverage_ref") else "matched"


def index(cid, rows, source):
    refs = {}
    for r in rows:
        if str(r[d4.CASE]).strip() != cid:
            raise ValueError("Cross-application evidence")
        i = r["_position"]
        if type(i) is not int or i < 0 or i in refs:
            raise ValueError("Invalid event pointer")
        e = m.parse(i, r)
        digest = fingerprint(r)
        refs[i] = {
            "row": i,
            "event": e.eid,
            "activity": e.act,
            "owner": e.owner,
            "utc_ns": e.time,
            "lifecycle": e.life,
            "event_sha256": digest,
            "uid": c.key(VERSION, source, cid, i, digest),
        }
    return refs


def cite(code, detail, refs):
    positions = [
        detail.get("anchor"),
        *detail.get("path", []),
        detail.get("witness"),
        *detail.get("related", []),
        *detail.get("corroboration", {}).get("return_rows", []),
    ]
    indices = list(dict.fromkeys(i for i in positions if i is not None))
    if any(type(i) is not int or i not in refs for i in indices):
        raise ValueError("Unresolved evidence reference")
    detail["citations"] = [refs[i]["uid"] for i in indices]
    detail["proof_sha256"] = c.key(
        VERSION,
        code,
        {
            k: v
            for k, v in detail.items()
            if k not in {"proof_sha256", "unverified_candidates"}
        },
    )
