"""Run language assistance separately from the frozen v8.0 experiment."""

import argparse
import json
import re
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

from v5.graph import ROOT, encode, key, sha
from v55.controls import cases
from v60.policy import Grant
from v80 import release
from v80.core import Case

from .assistant import ask, propose, review
from .local import (
    DEFAULT_MODEL,
    DEFAULT_PYTHON,
    HOME,
    SPEC,
    Local,
    ModelError,
    verify_model,
)

BASE = ROOT / "results/loan/workflow_v81"
V80 = "84e2f06cf2f886b4cd899c4072c5320e44d737a9e562b3c3eb3fa9875759f5cf"
LOCK = HOME / "lock.json"


def sources():
    files = [
        ROOT / "Run-V81.ps1",
        ROOT / "V8.1.md",
        ROOT / "V8.0.sha256",
        ROOT / "data/processed/loan_inventory_2008_48.json",
    ]
    files.extend(p for p in HOME.iterdir() if p.is_file() and p != LOCK)
    if any(p.is_symlink() or not p.resolve().is_relative_to(ROOT) for p in files):
        raise ValueError("Unexpected source location")
    return {
        p.relative_to(ROOT).as_posix(): sha(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in sorted(files)
    }


def check_source(pin):
    if (
        not LOCK.is_file()
        or LOCK.is_symlink()
        or sha(LOCK.read_bytes().replace(b"\r\n", b"\n")) != pin
        or json.loads(LOCK.read_bytes()) != sources()
    ):
        raise ValueError("Changed language release")
    release.verify_lock(V80)


def _path(kind, digest):
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid draft fingerprint")
    path = BASE / kind / (digest + ".json")
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Unexpected review location")
    return path


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write((encode(data) + "\n").encode())
    return path


def save_draft(draft):
    return _save(_path("drafts", draft["digest"]), draft)


def record_review(digest, reviewer, decision):
    draft = json.loads(_path("drafts", digest).read_bytes())
    if draft["digest"] != digest:
        raise ValueError("Wrong draft")
    receipt = review(draft, reviewer, decision)
    return _save(_path("reviews/" + reviewer, digest), receipt)


def demo(model):
    rows = next(rows for _, name, rows, _ in cases() if name == "bounded_contact")
    grant = Grant(
        "fixture",
        "auditor",
        "audit",
        True,
        False,
        False,
        frozenset(r["EventID"] for r in rows),
    )
    return ask(Case(rows), grant, "Xem đầy đủ bằng chứng R12", model)


def query(path, question, model):
    data = json.loads(path.read_bytes())
    if type(data.get("events")) is not list or not all(
        type(e) is str for e in data["events"]
    ):
        raise ValueError("An explicit allowlist is required")
    data["events"] = frozenset(data["events"])
    grant = Grant(**data)
    if not grant.level(grant.case):
        return {"kind": "withheld"}
    logs, _ = release.load("dev", False)
    if grant.case not in logs:
        return {"kind": "withheld"}
    return ask(Case(logs[grant.case]), grant, question, model)


def audit(model):
    # Developer checks, never used to claim held-out intent accuracy.
    logs, _ = release.load("dev", False)
    probes = [
        ("Trạng thái R12", "status"),
        ("Kết quả kiểm tra R20 là gì?", "status"),
        ("R17 cần bổ sung gì?", "missing"),
        ("R15 tham chiếu đến khoản nào?", "references"),
        ("Xem đầy đủ bằng chứng R20", "exact"),
        ("R12 cần đối soát thông tin nào?", "missing"),
        ("R01 đạt hay không?", "status"),
        ("Điều nào liên quan đến R05?", "references"),
    ]
    out = []
    for cid, rows in sorted(logs.items()):
        case = Case(rows)
        if not case.paths("R20"):
            continue
        grant = Grant(
            cid,
            "auditor",
            "audit",
            True,
            False,
            False,
            frozenset(
                e.eid
                for e in case.graph.events
                if e.eid and int(key("v81", cid, e.eid), 16) % 2 == 0
            ),
        )
        if probes[len(out)][1] == "exact" and not any(
            set(p) <= grant.events for p in case.paths("R20")[0]
        ):
            continue
        q, expected = probes[len(out)]
        before = key(case.record)
        base = ask(case, grant, q, None)
        response = ask(case, grant, q, model)
        if response.get("mode") != "local_llm":
            raise ModelError("Audit needs real model inference")
        fields = (
            "kind",
            "rule",
            "status",
            "evidence",
            "scope",
            "legal_verdict",
            "policy",
        )
        if (
            before != key(case.record)
            or base.get("intent") != expected
            or response["intent"] != expected
            or any(base.get(k) != response.get(k) for k in fields)
        ):
            raise ValueError("Changed decision or disclosure")
        out.append(
            {
                "question": q,
                "expected": expected,
                "predicted": response["model_intent"],
                "corrected": response["route_corrected"],
            }
        )
        if len(out) == len(probes):
            break
    if len(out) != len(probes):
        raise ValueError("Insufficient dev probes")
    return {
        "cohort": "dev",
        "cases": len(out),
        "probes": out,
        "raw_intent_matches": sum(r["expected"] == r["predicted"] for r in out),
        "changed_decisions": 0,
        "changed_disclosures": 0,
    }


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument(
        "mode", choices=("check", "test", "demo", "ask", "audit", "draft", "review")
    )
    p.add_argument("--pin", default=None)
    p.add_argument("--symbolic-only", action="store_true")
    p.add_argument("--python", type=Path, default=DEFAULT_PYTHON)
    p.add_argument("--model-path", type=Path, default=DEFAULT_MODEL)
    p.add_argument("--grant", type=Path)
    for arg in ("question", "clause", "digest", "reviewer", "decision"):
        p.add_argument("--" + arg)
    p.add_argument("--part", type=int)
    args = p.parse_args(argv)
    m = args.mode
    for field, mode in [
        ("grant", "ask"),
        ("question", "ask"),
        ("clause", "draft"),
        ("digest", "review"),
        ("reviewer", "review"),
        ("decision", "review"),
    ]:
        if (getattr(args, field) is not None) != (m == mode):
            p.error(field + " required only for " + mode)
    if (args.symbolic_only and m not in ("demo", "ask")) or (
        args.part is not None and m != "draft"
    ):
        p.error("Invalid mode options")
    pin = (
        args.pin if args.pin is not None else (ROOT / "V8.1.sha256").read_text().strip()
    )
    check_source(pin)
    if m == "check":
        status = release.check(V80)
        verify_model(args.model_path)
        if not args.python.is_file():
            raise ModelError("Missing isolated runtime")
        return {
            "base": status,
            "model": SPEC["model"],
            "revision": SPEC["revision"],
            "pin": pin,
            "weights_verified": True,
            "inference_test": "Demo",
        }
    if m == "test":
        subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "v81", "v80", "--tb=short"],
            cwd=ROOT,
            check=True,
        )
        return {"tests": "PASS"}
    if m == "review":
        path = record_review(args.digest, args.reviewer, args.decision)
        return {"receipt": str(path), "activated": False}
    ctx = (
        nullcontext(None) if args.symbolic_only else Local(args.python, args.model_path)
    )
    with ctx as model:
        if m == "demo":
            result = demo(model)
        elif m == "audit":
            result = audit(model)
        elif m == "draft":
            draft = propose(args.clause, model, 1 if args.part is None else args.part)
            path = save_draft(draft)
            result = {"file": str(path), "proposal": draft}
        else:
            result = query(args.grant, args.question, model)
        if result.get("kind") == "withheld":
            return result
        return {
            "result": result,
            "model": SPEC["model"] if model else None,
            "inference": model.audit if model else [],
            "v80_pin": V80,
            "v81_pin": pin,
        }
