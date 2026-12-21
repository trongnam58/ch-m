"""Rebuild dev inside a temporary, allowlisted source + private dependency snapshot."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from v52.publication import publish

from . import release as r


def _environment():
    env = dict(os.environ)
    for k in ("PYTHONPATH", "PYTHONHOME", "PYTEST_ADDOPTS"):
        env.pop(k, None)
    env["PYTHONNOUSERSITE"] = "1"
    return env


def tests(folder):
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "-p",
            "no:cacheprovider",
            "v82/tests",
            "v83/tests",
        ],
        cwd=folder,
        env=_environment(),
        check=True,
    )


def inventory():
    names = {"V8.0.sha256", "V8.1.sha256", "V8.2.sha256", "V8.3.sha256"}
    for name in (
        "v80/legacy.json",
        "v80/lock.json",
        "v81/lock.json",
        "v82/lock.json",
        "v83/lock.json",
    ):
        names.add(name)
        names.update(json.loads((r.ROOT / name).read_bytes()))
    private = {n for n in names if n.startswith(("scratch/", "results/"))}
    for name in names:
        path = r.ROOT / name
        if (
            path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(r.ROOT)
            or path.relative_to(r.ROOT).as_posix() != name
            or ".." in Path(name).parts
        ):
            raise ValueError("Invalid package member")
    if any(
        "/heldout/" in n
        or "/external/" in n
        or n.startswith("results/loan/workflow_v83/")
        for n in private
    ):
        raise ValueError("Unexpected protected split")
    return {"source.zip": names - private, "private-dev.zip": private}


def _snapshot(dest, root):
    artifacts = {}
    for name, files in inventory().items():
        path = dest / name
        with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=4) as z:
            for member in sorted(files):
                z.write(r.ROOT / member, member)
        with ZipFile(path) as z:
            if set(z.namelist()) != files or z.testzip() is not None:
                raise ValueError("Invalid reproduction archive")
            z.extractall(root)
        artifacts[name] = r.digest(path)
    return artifacts


def _rebuild(root, pin):
    tests(root)
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            "-u",
            "-m",
            "v83",
            "dev",
            "--lock-sha256",
            pin,
        ],
        cwd=root,
        env=_environment(),
        check=True,
    )
    return r.digest(root / r.OUT.relative_to(r.ROOT) / "dev" / "manifest.json")


def package(pin):
    """No fresh dev run is published if the original run already exists."""
    from concurrent.futures import ThreadPoolExecutor

    r.check(pin)
    dev = r.OUT / "dev"
    with (
        publish(r.OUT / "reproduction") as dest,
        TemporaryDirectory(prefix="b83_") as temp,
    ):
        root = Path(temp)
        artifacts = _snapshot(dest, root)
        with ThreadPoolExecutor(max_workers=1) as worker:
            rebuilt = worker.submit(_rebuild, root, pin)
            if not dev.exists():
                r.experiment("dev", pin)
            r.inspect(dev, pin)
            manifest = r.digest(dev / "manifest.json")
            if rebuilt.result() != manifest:
                raise ValueError("Independent replay differs")
        r.verify(pin)
        record = {
            "status": "PASS",
            "manifest": manifest,
            "source_sha256": pin,
            "clean_replay": True,
            "tests": "PASS",
            "artifacts": artifacts,
            "heldout_read": False,
        }
        r.write(dest / "verified.json", record)
    return record
