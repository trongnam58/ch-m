"""One owner invocation, two independently checkable releases and no automatic retry."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from research.bpic83.inputs import DEV, SOURCE, read, verified
from v52.publication import publish, unused
from v83 import release
from v84 import freeze
from v84.__main__ import verify as verify_base

from . import bridge, utility
from .report import controls, render

HOME = Path(__file__).resolve().parent
ROOT = release.ROOT
OUT = release.OUT.parent / "study_v841"
LOCK = HOME / "study.lock.json"
ENGINE = "5b869367b1e2d2648dedd6ad6164b8d0d3418002a22c2543bc47657c78c7ec88"
FILES = ("utility.json", "controls.json", "SUMMARY.md")
PROOF = Path.home() / "BPIC83-private/verified-v83.json"


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def sources():
    files = [ROOT / "Run-Study841.ps1", ROOT / "BPIC841.md"]
    files.extend(
        p
        for p in HOME.rglob("*")
        if p.is_file()
        and p != LOCK
        and "__pycache__" not in p.parts
        and p.suffix in {".py", ".md", ".json", ".ps1"}
    )
    if any(p.resolve() != p or not p.is_relative_to(ROOT) for p in files):
        raise ValueError("Unexpected study source link")
    return {
        "version": "8.4.1",
        "engine": ENGINE,
        "source83": SOURCE,
        "dev83": DEV,
        "files": {
            p.relative_to(ROOT).as_posix(): sha256(normalized(p)).hexdigest()
            for p in sorted(files)
        },
    }


def base():
    verify_base()
    freeze.verify(ENGINE)
    if OUT.resolve() != OUT or not OUT.is_relative_to(ROOT):
        raise ValueError("Study results must be local")
    if read(PROOF) != read(release.OUT / "reproduction/verified.json"):
        raise ValueError("Independent v8.3 receipt mismatch")
    return release.canonical(sources())


def lock(pin=None):
    raw = normalized(LOCK)
    digest = sha256(raw).hexdigest()
    if pin is not None and digest != pin:
        raise ValueError("Wrong study lock")
    stamp = json.loads(raw)
    if stamp["sources"] != sources() or stamp["dev"] != release.digest(
        OUT / "dev/manifest.json"
    ):
        raise ValueError("Unified source, protocol or dev receipt changed")
    return digest


def unused_official():
    if not release.frozen.OFFICIAL.is_file():
        raise FileNotFoundError("Missing BPIC input. Readiness checks existence only.")
    old = release.frozen.old
    for root in (
        OUT,
        release.OUT,
        release.OUT.parent / "workflow_v82",
        release.OUT.parent / "workflow_v81",
        release.frozen.BASE,
        old.BASE,
        old.frozen.BASE,
        old.frozen.frozen.BASE,
        old.frozen.release.BASE,
    ):
        for name in (
            "heldout",
            "official-attempt.json",
            "official-completed.json",
            "official-failed.json",
        ):
            unused(root / name)


def identity(pin):
    return {"study_sha256": pin, "dev_manifest": read(LOCK)["dev"]}


def manifest(folder, data, source, study_pin):
    technical = release.OUT / data["split"] / "manifest.json"
    if release.digest(technical) != data["manifest"]:
        raise ValueError("Changed operator manifest")
    if any(p.resolve() != p or not p.is_file() for p in folder.iterdir()):
        raise ValueError("Unexpected result path")
    if {p.name for p in folder.iterdir()} - {"manifest.json"} != set(FILES):
        raise ValueError("Missing or extra aggregate result")
    return {
        "version": "8.4.1",
        "source": source,
        "study_sha256": study_pin,
        "split": data["split"],
        "sample": read(technical)["sample"],
        "technical_manifest": data["manifest"],
        "files": {name: release.digest(folder / name) for name in FILES},
    }


def inspect(folder, data, source, study_pin):
    stamp = read(folder / "manifest.json")
    if stamp != manifest(folder, data, source, study_pin):
        raise ValueError("Study file, sample or upstream manifest mismatch")
    counts = read(folder / "utility.json")
    stats = data["summary"]
    if (
        counts["cases"] != stats["cases"]
        or counts["stable"] != stats["stats"]["decisive"]
    ):
        raise ValueError("E4 denominator differs from technical run")
    if data["split"] == "heldout" and release.digest(
        folder / "controls.json"
    ) != release.digest(OUT / "dev/controls.json"):
        raise ValueError("Synthetic results must be identical to the dev controls")
    expected = render(data, stamp["sample"], counts, read(folder / "controls.json"))
    if expected.encode() != (folder / "SUMMARY.md").read_bytes():
        raise ValueError("Inconsistent combined report")
    return release.digest(folder / "manifest.json")


def build(folder, split, source, study_pin=None, *, confirmed=False):
    logs, sample, data = bridge.technical(split, confirmed=confirmed)
    print(
        "Checking v8.4.1 explanations and simulated access on the same cohort...",
        flush=True,
    )
    operators = release.integration._json_lines(release.OUT / split / "operator.jsonl")
    counts = utility.evaluate(logs, operators)
    del logs
    checks = read(OUT / "dev/controls.json") if confirmed else controls()
    release.write(folder / "utility.json", counts)
    release.write(folder / "controls.json", checks)
    (folder / "SUMMARY.md").write_bytes(render(data, sample, counts, checks).encode())
    if base() != source:
        raise ValueError("Sources changed during study")
    release.write(folder / "manifest.json", manifest(folder, data, source, study_pin))
    return inspect(folder, data, source, study_pin)


def dev():
    source = base()
    target = OUT / "dev"
    replay = target.exists()
    if LOCK.exists():
        lock()
    with TemporaryDirectory() if replay else publish(target) as tmp:
        digest = build(Path(tmp).resolve(), "dev", source)
    if inspect(target, verified("dev"), source, None) != digest:
        raise ValueError("Non-reproducible development results")
    return {
        "status": "PASS",
        "mode": "dev",
        "manifest": digest,
        "replay": replay,
        "heldout_read": False,
        "report": str(target / "SUMMARY.md"),
    }


def ready(pin=None):
    source = base()
    digest = lock(pin)
    unused_official()
    status = release.ready(SOURCE, DEV)
    if status["status"] != "PASS" or status["heldout_read"] is not False:
        raise ValueError("Technical preflight failed")
    dev_hash = inspect(OUT / "dev", verified("dev"), source, None)
    if dev_hash != read(LOCK)["dev"] or lock(digest) != digest:
        raise ValueError("Development results changed")
    unused_official()
    return {
        "status": "PASS",
        "mode": "ready",
        "heldout_read": False,
        "study_sha256": digest,
        "dev_manifest": dev_hash,
        "source": source,
    }


def report(pin=None):
    """Read completed results without invoking a log loader, even after a crash."""
    source = base()
    digest = lock(pin)
    ident = identity(digest)
    unused(OUT / "official-failed.json")
    if read(OUT / "official-attempt.json") != ident | {"state": "started"}:
        raise ValueError("Missing or inconsistent study intent")
    receipt = read(OUT / "official-completed.json")
    target = OUT / "heldout"
    inspect(OUT / "dev", verified("dev"), source, None)
    result = inspect(target, verified("heldout"), source, digest)
    if receipt != ident | {"state": "completed", "manifest": result}:
        raise ValueError("Incomplete or inconsistent owner receipt")
    return {
        "status": "PASS",
        "mode": "report",
        "manifest": result,
        "report": str(target / "SUMMARY.md"),
        "raw_log_read": False,
    }


def owner(pin, *, confirmed=False):
    if confirmed is not True or not isinstance(pin, str) or not pin:
        raise ValueError("Owner confirmation and independent study lock required")
    state = ready(pin)
    target = OUT / "heldout"
    with release._one_attempt(OUT, identity(pin)) as receipt:
        with publish(target) as folder:
            result = build(folder, "heldout", state["source"], pin, confirmed=True)
        lock(pin)
        if result != inspect(target, verified("heldout"), state["source"], pin):
            raise ValueError("Published study changed")
        receipt["manifest"] = result
    return report(pin) | {"mode": "heldout", "raw_log_read": True}
