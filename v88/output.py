"""Write, re-render and verify one result folder. No computation of results."""

import csv
import hashlib
import json
from pathlib import Path

from . import VERSION

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "loan" / "workflow_v88"
FILES = ("metrics.json", "REPORT.md", "risk_coverage.png", "queue.csv")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_digest():
    """Pins every v8.8 module, including the pre-registered hypotheses in protocol.py."""
    h = hashlib.sha256()
    for p in sorted((ROOT / "v88").glob("*.py")):
        h.update(p.name.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8", newline="\n"
    )


def _queue_csv(metrics, path):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["atom", "audience", "records", "violations"], lineterminator="\n"
        )
        w.writeheader()
        w.writerows(metrics["decisions"]["queue"])


def render(metrics, folder):
    from .report import write

    _queue_csv(metrics, folder / "queue.csv")
    write(metrics, folder)
    files = {name: sha(folder / name) for name in FILES}
    manifest = {"version": VERSION, "code": metrics["audit"]["code"], "files": files}
    write_json(folder / "manifest.json", manifest)


def save(metrics, folder, code):
    """`code` is the digest taken when the run started; an edit during the run shows up
    as a mismatch in problems(), so stale results cannot pass as current."""
    metrics["audit"]["version"] = VERSION
    metrics["audit"]["code"] = code
    folder.mkdir(parents=True, exist_ok=True)
    write_json(folder / "metrics.json", metrics)
    # Render from the saved file so that `report` later reproduces the same bytes.
    render(read_json(folder / "metrics.json"), folder)
    return metrics


def problems(folder):
    """Empty when every file matches its manifest and the current code produced them."""
    if not (folder / "manifest.json").is_file():
        return ["no manifest in " + str(folder)]
    manifest = read_json(folder / "manifest.json")
    if set(manifest.get("files", {})) != set(FILES):
        return ["manifest of " + str(folder) + " does not list exactly " + ", ".join(FILES)]
    out = [
        "changed " + n
        for n, h in manifest["files"].items()
        if not (folder / n).is_file() or sha(folder / n) != h
    ]
    if manifest["code"] != code_digest():
        out.append("v88 code differs from the code that produced " + str(folder))
    return out
