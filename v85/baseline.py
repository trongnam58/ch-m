"""Development inputs. There is deliberately no selector for other cohorts."""

import hashlib
import json
from pathlib import Path

from research.bpic83.inputs import verified
from research.bpic841 import study
from v52.release import load
from v83 import release

PIN = "558c0613cd864418e9e17cba692060d299602286b112f0d6ca41bfd340c6f169"
OUT = release.OUT.parent / "workflow_v85"


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def source(files):
    return digest(
        [PIN, *[Path(p).read_bytes().replace(b"\r\n", b"\n").decode() for p in files]]
    )


def inputs():
    if OUT.resolve() != OUT or not OUT.is_relative_to(release.ROOT):
        raise ValueError("Unexpected output path")
    study.lock(PIN)
    source_id = study.base()
    data = verified("dev")
    study.inspect(study.OUT / "dev", data, source_id, None)
    logs, sample = load("dev", False)
    if (
        sample != study.read(release.OUT / "dev/manifest.json")["sample"]
        or len(logs) != 125
    ):
        raise ValueError("Only the frozen dev cohort is accepted")
    return logs, data
