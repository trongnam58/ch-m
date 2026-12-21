"""One front door for checking, benchmarking, local QA and the BPIC55 pilot."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from v5.graph import ROOT
from v55 import feedback, study
from v60.policy import Grant

from . import release
from .baseline import PIN, isolated
from .core import Case
from .explain import answer, render, schema


def ask(question, grant_path, proposal):
    # For a trusted local operator. Grants must come from a trusted administrator.
    g = json.loads(grant_path.read_bytes())
    if type(g["events"]) is not list:
        raise ValueError("Expected explicit event allowlist")
    g["events"] = frozenset(g["events"])
    grant = Grant(**g)
    logs, _ = release.load("dev", False)
    if grant.case not in logs or not grant.level(grant.case):
        return {"kind": "withheld"}
    packet = answer(Case(logs[grant.case]), question, grant)
    if packet["kind"] == "withheld":
        return packet
    obj = json.loads(proposal.read_bytes()) if proposal else None
    return {"result": render(packet, obj), "schema": schema(packet)}


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument(
        "mode", choices=(*release.MODES, *("verify-" + s for s in release.SPLITS))
    )
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--confirm-heldout", action="store_true")
    parser.add_argument("--confirm-external", action="store_true")
    for key in ("register", "reply", "grant", "proposal"):
        parser.add_argument("--" + key, type=Path)
    for key in ("question", "gold-sha256", "register-sha256", "output"):
        parser.add_argument("--" + key)
    a = parser.parse_args(argv)
    pin = a.lock_sha256
    mode = a.mode
    release.boundary(mode, a.confirm_heldout, a.confirm_external)
    for field, required in (
        ("register", "feedback"),
        ("register_sha256", "feedback"),
        ("reply", "feedback"),
        ("output", "feedback"),
        ("gold_sha256", "score"),
        ("question", "ask"),
        ("grant", "ask"),
    ):
        if (getattr(a, field) is not None) != (mode == required):
            parser.error(field + " is required only for " + required)
    if a.proposal and mode != "ask":
        parser.error("proposal is for ask only")
    if mode.removeprefix("verify-") in release.SPLITS:
        return release.run(mode, pin, a.workers, a.confirm_heldout, a.confirm_external)
    status = release.check(pin)
    if mode == "check":
        return status
    if mode == "test":
        subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "v80", "-q", "--tb=short"],
            cwd=ROOT,
            check=True,
        )
        isolated("test")
        return status
    if mode == "ask":
        return ask(a.question, a.grant, a.proposal)
    dev = release.old.BASE / "dev"
    if mode == "feedback":
        if (
            not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,55}", a.output)
            or Path(a.output).is_reserved()
        ):
            raise ValueError("Invalid output name")
        root = release.BASE / "feedback"
        if root.is_symlink() or root.resolve() != root:
            raise ValueError("Unexpected path")
        return feedback.run(
            dev, root / a.output, a.register, a.register_sha256, a.reply, PIN
        )
    home = release.old.STUDY
    if mode == "study" and home.exists():
        design, packs = study._design(dev, PIN)
        study._check(home / "design.json", study._bytes(design))
        for person in study.READERS:
            study._check(home / f"{person}.html", study._page(packs[person]))
        return {
            "study": study.ID,
            "existing": True,
            "location": str(home),
            "tasks": study.N,
        }
    return study.run(mode, home, dev, PIN, a.gold_sha256)


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
