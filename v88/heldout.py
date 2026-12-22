"""One owner run: v8.4.1 opens D4 once and v8.8 scores the same cohort from memory.

The v8.4.1 gate stays in charge of D4: study lock, one-attempt receipts, no retry.
This module wraps the v5.2 loader that v8.3 resolves at call time, the same seam as
research.bpic841.bridge.observe. The wrapper passes every call through unchanged, keeps
one deep copy of the expected cohort in RAM, restores the loader on exit and never
raises into the owner run. A later failure in v8.3 or v8.4.1 therefore still leaves the
cohort for v8.8 to score. There is no disk copy of the log and no second load. The v8.8
code and hypotheses are pinned by the digest of the dev results and of a rehearsal of
this exact path on dev.
"""

import copy
import traceback
from contextlib import contextmanager
from pathlib import Path

from v52 import release as provider
from v52.publication import publish, unused

from . import evaluate, output, protocol

DEV = output.RESULTS / "dev"
REHEARSAL = output.RESULTS / "rehearsal"
HELDOUT = output.RESULTS / "heldout"
ATTEMPT = output.RESULTS / "heldout-attempt.json"
FAILED = output.RESULTS / "heldout-failed.json"


@contextmanager
def capture(expected, on_open=None):
    """Yield a state dict; state["cohort"] becomes a deep copy of (logs, sample).

    Only the first call for the expected split is copied; every other call passes
    through untouched. Errors of the wrapper itself go to state["errors"].
    """
    original = provider.load
    state = {"cohort": None, "errors": []}

    def forward(requested, confirmed):
        wanted = (
            state["cohort"] is None
            and requested == expected
            and confirmed is (expected == "heldout")
        )
        if wanted and on_open is not None:
            try:
                on_open()
            except Exception as exc:  # noqa: BLE001 - must never block the owner run
                state["errors"].append("receipt: " + repr(exc))
        result = original(requested, confirmed)
        if wanted:
            try:
                state["cohort"] = copy.deepcopy(result)
            except Exception as exc:  # noqa: BLE001 - must never block the owner run
                state["errors"].append("copy: " + repr(exc))
        return result

    provider.load = forward
    try:
        yield state
    finally:
        provider.load = original


def _cohort(state):
    if state["cohort"] is None:
        raise ValueError("No cohort captured. " + "; ".join(state["errors"]))
    logs, sample = state["cohort"]
    if sample.get("evaluated_cases") != len(logs):
        raise ValueError("Captured cohort does not match its sample record")
    return logs, sample


def _verified(split):
    """v8.3's published outputs, or None if v8.3 did not complete after the load."""
    from research.bpic83.inputs import verified

    try:
        return verified(split), None
    except Exception as exc:  # noqa: BLE001 - scored from the v5.3 ledger alone
        return None, repr(exc)


def rehearse(folder=REHEARSAL, workers=8):
    """The D4 path on dev: same capture, same scoring, dev model applied to dev."""
    from research.bpic841 import study

    if folder.exists():
        issues = output.problems(folder)
        if issues:
            raise FileExistsError(
                f"{folder} comes from other code or was edited; remove it and rehearse again: "
                + "; ".join(issues)
            )
        return output.read_json(folder / "metrics.json")
    code = output.code_digest()
    model = evaluate.dev_model()
    with capture("dev") as state:
        status = study.dev()
    logs, _ = _cohort(state)
    data, problem = _verified("dev")
    if data is None:
        raise ValueError("Verified dev outputs are missing: " + problem)
    metrics = evaluate.score(logs, data, "dev", workers, model=model, mode="rehearsal")
    metrics["audit"]["study_v841"] = {k: status[k] for k in ("status", "mode", "manifest")}
    with publish(folder) as tmp:
        output.save(metrics, Path(tmp), code)
    return metrics


def _settled(folder, mode):
    issues = output.problems(folder)
    if not issues:
        audit = output.read_json(folder / "metrics.json")["audit"]
        if audit.get("mode") != mode or audit.get("split") != "dev":
            issues.append(f"{folder} holds a {audit.get('mode')} result, expected {mode}")
    return issues


def preflight(code_pin):
    """Everything that can fail without D4 fails here, before the owner run."""
    if not code_pin or output.code_digest() != code_pin:
        raise ValueError("v8.8 code differs from the pinned code")
    issues = _settled(DEV, "dev") + _settled(REHEARSAL, "rehearsal")
    if issues:
        raise ValueError("Run dev and rehearsal with the pinned code first: " + "; ".join(issues))
    for path in (HELDOUT, ATTEMPT, FAILED):
        unused(path)


def owner(pin, code_pin, *, confirmed=False, workers=8):
    from research.bpic841 import study

    if confirmed is not True or not isinstance(pin, str) or not pin:
        raise ValueError("Owner confirmation and the v8.4.1 study lock are required")
    preflight(code_pin)
    model = evaluate.dev_model()
    identity = {
        "study_sha256": pin,
        "code_sha256": code_pin,
        "dev_manifest": output.sha(DEV / "manifest.json"),
        "rehearsal_manifest": output.sha(REHEARSAL / "manifest.json"),
        "hypotheses_fixed": protocol.FIXED,
        "invariants": model.sizes(),
    }

    def opened():
        unused(ATTEMPT)
        output.write_json(ATTEMPT, identity | {"state": "started"})

    status = error = None
    state = {"cohort": None, "errors": []}
    try:
        with capture("heldout", opened) as state:
            try:
                status = study.owner(pin, confirmed=True)
            except Exception as exc:  # noqa: BLE001 - v8.4.1 wrote its receipt.
                error = exc
        if state["cohort"] is None:
            raise error or ValueError("The D4 loader was never reached")
        logs, sample = _cohort(state)
        data, upstream = _verified("heldout")
        metrics = evaluate.score(logs, data, "heldout", workers, model=model)
        del logs
        metrics["audit"] |= {
            "owner": identity,
            "sample": sample,
            "v83_unverified_reason": upstream,
            "capture_errors": state["errors"],
            "study_v841": (
                {k: status[k] for k in ("status", "mode", "manifest")}
                if status
                else {"status": "FAILED", "error": repr(error)}
            ),
        }
        with publish(HELDOUT) as tmp:
            output.save(metrics, Path(tmp), code_pin)
    except BaseException:
        if ATTEMPT.exists():  # D4 was read: leave a record, never retry.
            output.write_json(FAILED, identity | {
                "state": "failed",
                "error": traceback.format_exc(),
                "owner_error": None if error is None else repr(error),
                "capture_errors": state["errors"],
            })
        raise
    if error is not None:
        raise error
    return metrics
