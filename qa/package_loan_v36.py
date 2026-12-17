"""Build a deterministic source-only release. Frozen files are never overwritten."""

import argparse
import subprocess
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.loan_v3 import common
from src.loan_v36 import PROTOCOL, release

OLD_COMMIT = "02577ab3c8b7ff6b5dfd48e9d20c8f034fffbe6b"
OLD_SHA = "8939c81f6b765d6ba33f5f65e328611e5d7b1ea8227066970794e2bfd5fe544a"
ARCHIVE = ROOT / "archive"
OLD = ARCHIVE / "bpic2017-workflow-v3.5.zip"
NEW = ARCHIVE / "bpic2017-workflow-v3.6.zip"


def pack(files):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as z:
        for name, content in sorted(files.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, content, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def check_v35():
    common.check_sha(OLD, OLD_SHA)
    with ZipFile(OLD) as z:
        names = z.namelist()
    batch = "".join(f"{OLD_COMMIT}:{name}\n" for name in names)
    stream = BytesIO(
        subprocess.check_output(
            ["git", "cat-file", "--batch"], cwd=ROOT, input=batch.encode()
        )
    )
    files = {}
    for name in names:
        header = stream.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"Missing frozen Git object for {name}")
        files[name] = stream.read(int(header[2])).replace(b"\r\n", b"\n")
        if stream.read(1) != b"\n":
            raise ValueError("Malformed Git object stream")
    if pack(files) != OLD.read_bytes():
        raise ValueError("Cannot reproduce v3.5 from the original Git snapshot")
    return {"files": len(files), "sha256": OLD_SHA, "commit": OLD_COMMIT}


def snapshot(pin):
    release.check(pin)
    sources = common.read(release.LOCK)["sources_lf"]
    names = set(sources) | {
        "configs/loan_v36_lock.json",
        "README.md",
        "docs/BPIC2017_WORKFLOW_V36.md",
    }
    with ZipFile(common.check_sha(OLD, OLD_SHA)) as z:
        names.update(n for n in z.namelist() if n.endswith(".md"))
    files = {}
    for name in sorted(names):
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError("Invalid packaging path")
        content = path.read_bytes().replace(b"\r\n", b"\n")
        if name in sources and sha256(content).hexdigest() != sources[name]:
            raise ValueError(f"Changed while packaging: {name}")
        files[name] = content
    if sha256(files["configs/loan_v36_lock.json"]).hexdigest() != pin:
        raise ValueError("Changed lock while packaging")
    return files


def publish(pin):
    files = snapshot(pin)
    raw = pack(files)
    with ZipFile(BytesIO(raw)) as z:
        if z.namelist() != sorted(files) or any(
            z.read(n) != v for n, v in files.items()
        ):
            raise ValueError("Archive check failed")
    digest = sha256(raw).hexdigest()
    outputs = {
        NEW: raw,
        NEW.with_suffix(".zip.sha256"): f"{digest}  {NEW.name}\n".encode(),
    }
    for path, content in outputs.items():
        if path.is_symlink() or (path.exists() and path.read_bytes() != content):
            raise ValueError(f"Refusing to replace {path.name}")
    for path, content in outputs.items():
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(content)
    return {"files": len(files), "sha256": digest, "source": pin}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check-v35", action="store_true")
    action.add_argument(
        "--freeze", action="store_true", help="Create the initial manifest once"
    )
    action.add_argument("--lock-sha256", help="Package or verify the exact release")
    args = parser.parse_args()
    if args.check_v35:
        result = check_v35()
    elif args.freeze:
        release.frozen.check(PROTOCOL["baseline_v35"])
        common.dump(release.LOCK, release.sources())
        result = {"source": common.digest(release.LOCK)}
    else:
        result = publish(args.lock_sha256)
    print(common.encode(result))


if __name__ == "__main__":
    main()
