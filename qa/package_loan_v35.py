"""Build and check a deterministic v3.5 source-only ZIP in the original checkout."""

import argparse
import hashlib
import io
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.loan_v35 import release

PREVIOUS = ROOT / "archive/bpic2017-workflow-v3.4.zip"
PREVIOUS_SHA = "1fe581ca7dfbe118abb1ebeace95cc7fa644058df6037ae5dfcb5434e9562888"
ZIP = PREVIOUS.with_name("bpic2017-workflow-v3.5.zip")


def inventory():
    if hashlib.sha256(PREVIOUS.read_bytes()).hexdigest() != PREVIOUS_SHA:
        raise ValueError("Unrecognized baseline archive")
    with ZipFile(PREVIOUS) as previous:
        names = set(previous.namelist())
        for name in names - {"README.md"}:
            if previous.read(name).replace(b"\r\n", b"\n") != content(name):
                raise ValueError(f"Frozen file differs: {name}")
    names.update(release.sources()["sources_lf"])
    names.update(
        {
            "configs/loan_v35_lock.json",
            "docs/BPIC2017_WORKFLOW_V35.md",
            "docs/BPIC2017_V34_POSTLOCK_QA.md",
            "qa/audit_v34_evidence.py",
            "qa/audit_v34_acquisition.py",
            "qa/audit_v34_human.py",
            "qa/audit_v34_workflow.py",
            "qa/screen_v34_dev.py",
            "qa/dev_loan_v35.py",
            "qa/package_loan_v35.py",
        }
    )
    return sorted(names)


def content(name):
    path = ROOT / name
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
        raise ValueError("Invalid release path")
    return path.read_bytes().replace(b"\r\n", b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-sha256", required=True)
    parser.add_argument("--require-staged", action="store_true")
    args = parser.parse_args()
    release.check(args.lock_sha256)
    names = inventory()
    # Compare the real index with the bytes being packaged, without staging any edits.
    index = subprocess.check_output(
        ["git", "ls-files", "--stage", "-z"], cwd=ROOT
    ).split(b"\0")
    staged = {}
    for entry in index:
        if entry:
            detail, name = entry.split(b"\t", 1)
            _, oid, stage = detail.split()
            if stage == b"0":
                staged[name.decode()] = oid.decode()
    mismatches = []
    data = io.BytesIO()
    with ZipFile(data, "w") as z:
        for name in names:
            raw = content(name)
            blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            if staged.get(name) != blob:
                mismatches.append(name)
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, raw, compress_type=ZIP_DEFLATED, compresslevel=9)
    print("Files differing from the Git index", len(mismatches))
    if mismatches:
        print("\n".join(mismatches))
        if args.require_staged:
            raise ValueError("Index is not the release")
    raw = data.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    with ZipFile(io.BytesIO(raw)) as z:
        if z.namelist() != names or any(z.read(k) != content(k) for k in names):
            raise ValueError("Archive verification failed")
    for path, value in [
        (ZIP, raw),
        (ZIP.with_suffix(".zip.sha256"), f"{digest}  {ZIP.name}\n".encode()),
    ]:
        if path.exists():
            if path.read_bytes() != value:
                raise ValueError(f"Refusing to replace {path.name}")
        else:
            with path.open("xb") as f:
                f.write(value)
    print(len(names), "verified source files", digest)


if __name__ == "__main__":
    main()
