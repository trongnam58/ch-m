"""Read-only report inputs. Never import a runner that opens the reserved log."""

import json
from pathlib import Path

from v83 import release

SOURCE = "dff508ce5026ba263970d38e812fc83e45c9d980ffb9a352fc017494c328f160"
DEV = "745ff9411a8d7064c15f994942da8f31e80b84e6b2e28b2aaadf0e2bd4cfe3a8"
HOME = Path(__file__).resolve().parent
RESULTS = release.OUT.parent / "bpic83_analysis"


def read(path):
    return json.loads(path.read_bytes())


def check_receipt(folder, split):
    if split == "dev":
        return DEV
    if split != "heldout":
        raise ValueError("Unsupported dataset")
    if (folder / "official-failed.json").exists():
        raise ValueError("Unresolved failed run")
    identity = {"source_sha256": SOURCE, "dev_manifest": DEV}
    start = read(folder / "official-attempt.json")
    receipt = read(folder / "official-completed.json")
    pin = receipt.get("manifest")
    if (
        start != identity | {"state": "started"}
        or not isinstance(pin, str)
        or len(pin) != 64
        or set(pin) - set("0123456789abcdef")
        or receipt != identity | {"state": "completed", "manifest": pin}
    ):
        raise ValueError("Expected a completed owner run for these pins")
    return pin


def verified(split):
    """No evaluation or automatic retry. Check only already-published outputs."""
    pin = check_receipt(release.OUT, split)
    root = release.OUT / split
    release.inspect(root, SOURCE, split, confirmed=split == "heldout", manifest_pin=pin)
    data = {
        k: read(root / (k + ".json"))
        for k in ("summary", "edges", "stress", "sql_audit")
    }
    if (
        release.digest(root / "manifest.json") != pin
        or release.frozen.hashes(root) != read(root / "manifest.json")["files"]
    ):
        raise ValueError("Outputs changed during report generation")
    return data | {"split": split, "manifest": pin}
