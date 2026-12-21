"""Observe the cohort returned by the frozen v8.3 input boundary in a private CLI."""

import copy
from contextlib import contextmanager

from research.bpic83.inputs import DEV, SOURCE, read, verified
from v52 import release as provider
from v83 import release


@contextmanager
def observe(split):
    """Forward the original call unchanged. No cache, alternate inputs or disk copy.

    v8.3 resolves the provider locally in _build. v8.0 already bound its own
    reference and v5.5 runs in an isolated process. Only v8.3 supplies E4.
    """
    original = provider.load
    captured = []

    def forward(requested, confirmed):
        if requested != split or confirmed is not (split == "heldout") or captured:
            raise ValueError("Unexpected second or mismatched cohort request")
        result = original(requested, confirmed)
        captured.append(copy.deepcopy(result))
        return result

    provider.load = forward
    try:
        yield captured
    finally:
        provider.load = original


def technical(split, *, confirmed=False, workers=4):
    if split not in ("dev", "heldout") or confirmed is not (split == "heldout"):
        raise ValueError("Invalid study split or confirmation")
    with observe(split) as captured:
        event = release.experiment(
            split,
            SOURCE,
            confirmed=confirmed,
            workers=workers,
            replay=not confirmed,
            dev_pin=DEV,
        )
    if len(captured) != 1:
        raise ValueError("Missing v8.3 input handoff")
    logs, sample = captured.pop()
    data = verified(split)
    path = release.OUT / split
    if (
        event["status"] != "PASS"
        or event["split"] != split
        or event["source_sha256"] != SOURCE
        or event["manifest"] != data["manifest"]
        or event["cases"] != len(logs)
        or sample != read(path / "manifest.json")["sample"]
        or sample["evaluated_cases"] != len(logs)
        or data["summary"]["cases"] != len(logs)
    ):
        raise ValueError("Mismatch between technical run and explanation sample")
    return logs, sample, data
