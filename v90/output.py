"""Write, re-render and verify one result folder. No computation of results."""

import hashlib
import json
from pathlib import Path

from v88.output import read_json, sha, write_json
from v89 import output as output89

from . import VERSION
from .gate import Gate

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "loan" / "workflow_v90"
FILES = ("metrics.json", "REPORT.md", "coverage.png")
MODEL = "model.json"


def code_digest() -> str:
    """Pins every module here, the fixed hypotheses in protocol.py and the v8.9 code underneath."""
    h = hashlib.sha256(output89.code_digest().encode())
    for p in sorted((ROOT / "v90").glob("*.py")):
        h.update(p.name.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def render(folder: Path) -> None:
    from .report import write

    metrics = read_json(folder / "metrics.json")
    write(metrics, folder)
    names = [*FILES, *([MODEL] if (folder / MODEL).is_file() else [])]
    files = {n: sha(folder / n) for n in names}
    write_json(
        folder / "manifest.json", {"version": VERSION, "code": metrics["audit"]["code"], "files": files}
    )


def save(metrics: dict, folder: Path, code: str, model: Gate | None = None) -> None:
    """`code` is the digest taken when the run started, so an edit during it shows up."""
    folder.mkdir(parents=True, exist_ok=True)
    audit = {**metrics["audit"], "version": VERSION, "code": code}
    write_json(folder / "metrics.json", {**metrics, "audit": audit})
    if model is not None:
        (folder / MODEL).write_text(json.dumps(model.dump()), encoding="utf-8", newline="\n")
    render(folder)


def problems(folder: Path) -> list[str]:
    if not (folder / "manifest.json").is_file():
        return [f"no manifest in {folder}"]
    manifest = read_json(folder / "manifest.json")
    if not set(FILES) <= set(manifest.get("files", {})) <= {*FILES, MODEL}:
        return [f"unexpected manifest in {folder}"]
    out = [
        f"changed {n}"
        for n, h in manifest["files"].items()
        if not (folder / n).is_file() or sha(folder / n) != h
    ]
    if manifest["code"] != code_digest():
        out.append(f"v90 or v89 code differs from the code that produced {folder}")
    return out
