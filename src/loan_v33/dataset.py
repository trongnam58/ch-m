"""One blinded query per application. Rebuild private truth from pinned source bytes."""

from collections import Counter, defaultdict
from decimal import Decimal

import networkx as nx
import pandas as pd
import pyarrow.parquet as pq

from src.loan_v3 import common, d4
from src.loan_v3.reasoning import clean
from src.loan_v32.dataset import blind, extract


def view_graph(events):
    """Single-source masked equality graph. Retain time and multiplicity, ignore spelling."""
    g = nx.DiGraph()
    for i, row in enumerate(blind(events)):
        node = ("event", i)
        g.add_node(
            node, color=("event", row["activity"], row["time"], row["lifecycle"])
        )
        for role in ("event_id", "offer_id"):
            if row[role] is None:
                continue
            key = ("id", row[role])
            link = (role, i)
            g.add_node(key, color=("id",))
            g.add_node(link, color=(role,))
            g.add_edge(node, link)
            g.add_edge(link, key)
    return g


def equivalent(a, b):
    return nx.is_isomorphic(a, b, node_match=lambda x, y: x["color"] == y["color"])


class Seen:
    """Compare masked observations only, including all recorded event multiplicities."""

    def __init__(self, prior):
        self.buckets = defaultdict(list)
        for events in prior:
            self.add(events)

    def add(self, events):
        graph = view_graph(events)
        colors = Counter(nx.get_node_attributes(graph, "color").values())
        bucket = self.buckets[frozenset(colors.items())]
        if any(equivalent(graph, other) for other in bucket):
            return False
        bucket.append(graph)
        return True


def build(frame, excluded=(), limit=None, prior=()):
    # The masked benchmark hides origin. Reject mixed namespaces before stripping them.
    for field in ("source", "version"):
        if field in frame and (
            frame[field].nunique(dropna=False) != 1
            or any(not isinstance(v, str) or not v.strip() for v in frame[field])
        ):
            raise ValueError(
                "Masked D4 requires one source and version. Use workflow for mixed records"
            )
    if any(not clean(k) for k in frame[d4.CASE].unique()):
        raise ValueError("Missing application ID")
    groups = frame.groupby(d4.CASE, sort=False, observed=True)
    seen = Seen(prior)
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
        if not seen.add(source):
            rejected["duplicate_or_overlap"] += 1
            continue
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
    prior = []
    if not dev:
        excluded = d4.source_exclusions(packets)
        prior = [r["events"] for r in cohort(d4.DEV_LOG, "dev", [])[0]]
    scope = [
        field for field in ("source", "version") if field in pq.read_schema(path).names
    ]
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
            *scope,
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
