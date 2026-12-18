"""Sampling commitment. This path reads only the application identifier column."""

import pandas as pd

from src.loan_v3 import common as c
from src.loan_v3 import d4
from v38 import release as prior

from . import PLAN

PACKETS = [
    c.ROOT / "results/loan" / name / "packet/protocol.json"
    for name in ("art8_pilot_v1", "art8_holdout_v1")
]
FILE = c.ROOT / "V4.0.1-cohort.json"


def identifiers(path, sha):
    table = pd.read_parquet(c.check_sha(path, sha), columns=[d4.CASE])
    return set(table[d4.CASE].dropna().astype(str))


def commitment(packets):
    cfg = PLAN["reserved"]
    if any(prior.PLAN["reserved"][k] != v for k, v in cfg.items()):
        raise ValueError("Sampling drift")
    exclude = d4.source_exclusions(packets) | identifiers(
        d4.DEV_LOG, c.CONFIG["dev_sha256"]
    )
    population = identifiers(prior.OFFICIAL, c.CONFIG["official_sha256"])
    ids = sorted(population - exclude, key=lambda x: c.key(cfg["seed"], x))[
        : cfg["size"]
    ]
    if len(ids) != cfg["size"] or set(ids) & exclude:
        raise ValueError("Sampling failure")
    return {
        **cfg,
        "ids_digest": c.key(ids),
        "exclusion_digest": c.key(sorted(exclude)),
        "protocols": sorted(c.digest(p) for p in packets),
        "input_sha256": c.CONFIG["official_sha256"],
    }


def verify(packets, digest):
    expected = c.read(c.check_sha(FILE, digest))
    if expected != commitment(packets):
        raise ValueError("Reserved commitment differs")
    return expected
