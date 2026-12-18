"""Keep the official read boundary in one place. All other modes use dev only."""

import json
from argparse import Namespace
from pathlib import Path

from pilot401 import release as pilot
from src.loan_v3 import common as c
from v5 import release as frozen
from v5.experiments.ranking import SEEDS
from v5.graph import CHANNELS, DEV, DEV_SHA, RESERVED, ROOT, key, sha
from v5.neural import bundle
from v38 import comparators
from v38 import release as v38
from v39 import experiment as prior
from v39 import release as v39
from v401 import PLAN as OLD_PLAN
from v401 import cohort, workflow

from . import VERSION
from .benchmark import ARMS, PRIMARY
from .controls import github

HOME = Path(__file__).resolve().parent
PLAN = json.loads((HOME / "protocol.json").read_bytes())
BASE = ROOT / "results/loan/workflow_v52"
LOCK = HOME / "lock.json"


def inputs():
    files = {"Run-V52.ps1", "V5.2.md"}
    for p in HOME.rglob("*"):
        if p.is_symlink():
            raise ValueError("Unexpected release symlink")
        if p.suffix in (".py", ".json", ".md", ".html", ".cjs") and p != LOCK:
            files.add(p.relative_to(ROOT).as_posix())
    return {
        "version": VERSION,
        "sources_lf": {k: sha(frozen.lf(k)) for k in sorted(files)},
    }


def check(pin):
    if (
        not pin
        or sha(frozen.lf("v52/lock.json")) != pin
        or json.loads(LOCK.read_bytes()) != inputs()
    ):
        raise ValueError("Invalid v5.2 source lock")
    if PLAN != json.loads((HOME / "protocol.json").read_bytes()):
        raise ValueError("Protocol changed during execution")
    frozen.check(PLAN["engine"])
    if PLAN["baseline"] != pilot.ENGINE:
        raise ValueError("Baseline mismatch")
    pilot.check(PLAN["pilot"])
    workflow.catalog(comparators.DEFAULT)
    github()
    bundle()
    if (
        PLAN["version"] != VERSION
        or PLAN["methods"] != list(ARMS)
        or PLAN["primary"] != PRIMARY
        or PLAN["channel"] != CHANNELS[0]
        or PLAN["bootstrap"] != OLD_PLAN["bootstrap"]
        or PLAN["stress"]["rates"] != OLD_PLAN["levels"]
        or PLAN["stress"]["seeds"] != OLD_PLAN["stress_seeds"]
        or PLAN["stress"]["faults"] != len(OLD_PLAN["faults"])
        or PLAN["stress"]["scenarios"] != 136
        or PLAN["retrieval"]["seeds"] != list(SEEDS)
        or PLAN["retrieval"]["rates"] != OLD_PLAN["levels"]
        or PLAN["upstream"] != comparators.PLAN["github"]["commit"]
    ):
        raise ValueError("Inconsistent experiment contracts")
    stamp = c.read(c.check_sha(cohort.FILE, PLAN["cohort"]))
    if (
        stamp["input_sha256"] != RESERVED
        or c.CONFIG["official_sha256"] != RESERVED
        or stamp["size"] != PLAN["sampled"]
        or stamp["seed"] != OLD_PLAN["reserved"]["seed"]
        or sorted(c.digest(p) for p in cohort.PACKETS) != stamp["protocols"]
    ):
        raise ValueError("Changed sample or exclusion packets")
    c.check_sha(DEV, DEV_SHA)
    return pin


def load(split, confirmed):
    official = split == "heldout"
    if split not in ("dev", "smoke", "heldout") or confirmed != official:
        raise ValueError("Explicit heldout mode and confirmation required")
    if not official:
        logs, sample, digest = v39.dataset(None, False)
        if digest != DEV_SHA or len(logs) != 125:
            raise ValueError("Dev cohort changed")
        if split == "smoke":
            logs = {k: logs[k] for k in sorted(logs)[:6]}
        return logs, {"split": split, "source": digest, "evaluated_cases": len(logs)}
    stamp = cohort.verify(cohort.PACKETS, PLAN["cohort"])
    if stamp["input_sha256"] != RESERVED or stamp["size"] != PLAN["sampled"]:
        raise ValueError("Official commitment changed")
    logs, sample, digest = v39.dataset(Namespace(review_protocols=cohort.PACKETS), True)
    if (
        digest != RESERVED
        or sample["split"] != "heldout_test"
        or stamp["ids_digest"] != sample["ids_digest"]
        or sample["sampled"] != stamp["size"]
        or sample["eligible"] != len(logs)
    ):
        raise ValueError("Mismatched heldout split")
    dev = v38.dev()
    if set(dev) & logs.keys():
        raise ValueError("Dev application in reserved cohort")
    independent, dropped = prior.cohort(dev, logs, False)
    if not independent or len(independent) + dropped != len(logs):
        raise ValueError("No independent cohort or inconsistent exclusions")
    if any(key(k) in bundle()["cases"] for k in independent):
        raise ValueError("Training overlap")
    return {cid: logs[cid] for cid in independent}, sample | {
        "source": digest,
        "shifted_aliases_removed": dropped,
        "evaluated_cases": len(independent),
        "commitment": PLAN["cohort"],
    }
