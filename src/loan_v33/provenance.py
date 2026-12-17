"""Recover the provenance omitted by the frozen expert graph. Never join on EventID alone."""

import pandas as pd
import pyarrow.parquet as pq

from src.evaluation.loan_compliance import iter_contexts
from src.loan_v3 import common, d4
from src.loan_v3.reasoning import timestamp

from .evidence import assess, identifier, is_anchor, normalize


class SourceRows:
    def __init__(self, path, digest):
        self.path = path
        self.digest = digest
        common.check_sha(path, digest)
        names = pq.read_schema(path).names
        fields = [k for k in ("source", "version") if k in names]
        self.groups = None
        if not fields:
            return
        if "source" not in fields:
            raise ValueError("Version needs a source namespace")
        columns = [d4.CASE, d4.ACT, d4.TIME, d4.LIFE, "OfferID", "EventID", *fields]
        frame = pd.read_parquet(
            path, columns=columns + (["CreditScore"] if "CreditScore" in names else [])
        )
        for k in fields:
            if any(not identifier(v) or identifier(v) != v for v in frame[k]):
                raise ValueError(f"Require a nonempty canonical string for {k}")
        self.frame = frame
        self.groups = dict(frame.groupby(d4.CASE, sort=False, observed=True).indices)

    def attach(self, case):
        if self.groups is None:
            return
        ids = self.groups.pop(case["case_id"], None)
        if ids is None:
            raise ValueError("Unknown or repeated application in context")
        frame = self.frame.iloc[ids]
        # Reproduce the original per-case occurrence numbering, including null IDs.
        ((_, _, facts),) = iter_contexts(frame, {}, include_all=True)
        expected = {f["event_node"]: f for group in facts.values() for f in group}
        events = case["events"]
        if len(expected) != len(ids) or len(ids) != len(events):
            raise ValueError("Event multiplicity changed")
        seen = set()
        # The expert graph can regroup nodes by offer. Restore the per-offer
        # source order via offsets in the original frame.
        positions = {}
        for idx, value in enumerate(frame["OfferID"]):
            offer = str(value) if pd.notna(value) and str(value).strip() else None
            positions.setdefault(offer, []).append(idx)
        sources = {}
        for offer, group in facts.items():
            for i, f in zip(positions[offer], group, strict=True):
                sources[f["event_node"]] = i
        for e in events:
            node = e["event_node"]
            f = expected.get(node)
            if (
                not f
                or node in seen
                or any(
                    e[k] != f[k] for k in ("event_id", "activity", "time", "lifecycle")
                )
                or (
                    e["activity"].startswith("O_")
                    and (
                        e["raw_offer_id"] != f.get("raw_offer_id")
                        or e["score"] != f.get("raw_credit_score")
                    )
                )
            ):
                raise ValueError("Event no longer matches original evidence")
            seen.add(node)
            i = sources[node]
            raw = frame.iloc[i]
            e.update(
                source=raw["source"], version=raw.get("version"), source_row=int(ids[i])
            )

    def finish(self):
        if self.groups:
            raise ValueError("Missing source applications")
        common.check_sha(self.path, self.digest)


def coordinator_note(case):
    """Never attach this to an experimental packet. Compute exclusions per anchor."""
    rows = [normalize(e) for e in case["events"]]
    full = {p.get("trigger"): p for p in case["assistance"]}
    dropped = [r["event_node"] for r in rows if not r["time"]]
    changes = []
    for a in rows:
        if not is_anchor(a):
            continue
        cutoff = timestamp(a["time"])
        if not dropped and cutoff is not None:
            continue
        node = a["event_node"]
        visible = (
            [a]
            if cutoff is None
            else [r for r in rows if r["time"] and timestamp(r["time"]) <= cutoff]
        )
        raw = next(p for p in assess(visible) if p["trigger"] == node)
        if raw["status"] != full[node]["status"] or cutoff is None:
            changes.append(
                {
                    "trigger": node,
                    "full": full[node]["status"],
                    "prefix": raw["status"],
                    "action": "verify_event_times",
                }
            )
    return {
        "undated_excluded": bool(dropped),
        "undated_nodes": dropped,
        "scope_changes": changes,
    }
