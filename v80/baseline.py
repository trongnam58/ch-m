"""Recreate the frozen v5.5 file set without renaming or editing current sources."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from v5.graph import ROOT, sha
from v55 import release as v55

HOME = Path(__file__).resolve().parent
PIN = "aba1e923263c94f9ed169a0556355aba56dceca798269269f2410c2f1f9b7fc8"


def snapshot(dest):
    for name, digest in json.loads((HOME / "legacy.json").read_bytes()).items():
        source = (
            HOME / "legacy-attributes.txt" if name == ".gitattributes" else ROOT / name
        )
        if (
            source.is_symlink()
            or not source.resolve().is_relative_to(ROOT)
            or not (dest / name).resolve().is_relative_to(dest)
        ):
            raise ValueError("Unexpected baseline path")
        data = source.read_bytes()
        normal = data if name.endswith(".parquet") else data.replace(b"\r\n", b"\n")
        if name.startswith("scratch/"):
            normal = normal.strip()
        if sha(normal) != digest:
            raise ValueError("v5.5 baseline drift: " + name)
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def isolated(mode="check", workers=2, *, confirmed=False, output=None):
    if mode not in ("check", "test", "heldout") or (mode == "heldout") != confirmed:
        raise ValueError("Explicit confirmation required for official data")
    if confirmed != (output is not None):
        raise ValueError("Unexpected output")
    with TemporaryDirectory(prefix="bpic55_") as tmp:
        sandbox = Path(tmp).resolve()
        snapshot(sandbox)
        cmd = [sys.executable, "-B", "-X", "utf8", "-m"]
        if mode == "test":
            cmd.extend(
                [
                    "pytest",
                    "-q",
                    "--tb=short",
                    "v55",
                    "v54",
                    "v53",
                    "v52",
                    "v5",
                    "v401",
                    "pilot401",
                ]
            )
        else:
            cmd.extend(["v55", mode, "--lock-sha256", PIN, "--workers", str(workers)])
            if confirmed:
                cmd.append("--confirm-heldout")
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("PYTHONPATH", "PYTHONHOME", "PYTEST_ADDOPTS")
        }
        result = subprocess.run(
            cmd,
            cwd=sandbox,
            env=env,
            check=True,
            stdout=None if mode == "test" else subprocess.PIPE,
        )
        if mode == "test":
            return
        # Progress lines from the nested benchmarks precede the final JSON.
        raw = result.stdout.decode("utf8")
        report = json.loads(raw[raw.rfind("\n{") + 1 :])
        if confirmed:
            import shutil

            base = sandbox / "results/loan/workflow_v55/heldout"
            if sha((base / "manifest.json").read_bytes()) != report["manifest_sha256"]:
                raise ValueError("Invalid baseline")
            shutil.copytree(base, output)
            v55.inspect(output, "heldout", PIN)
        return report
