"""Write, re-render and verify one result folder. No computation of results."""

import hashlib
import json
from pathlib import Path

from . import VERSION
from .gate import Gate

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "loan" / "workflow_v90"
FILES = ("metrics.json", "REPORT.md", "coverage.png")
MODEL = "model.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def code_digest() -> str:
    """Pins every module, the fixed hypotheses in protocol.py and the packaged data. Tests are left out."""
    home = ROOT / "v90"
    files = {p.relative_to(home).as_posix(): p for e in ("py", "json") for p in home.rglob(f"*.{e}")}
    h = hashlib.sha256()
    for name, p in sorted(files.items()):
        if "tests" in p.relative_to(home).parts:
            continue
        h.update(name.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def render(folder: Path) -> None:
    from .report import write

    metrics = read_json(folder / "metrics.json")
    write(metrics, folder)
    names = [*FILES, MODEL] if (folder / MODEL).is_file() else FILES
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
        out.append(f"v90 code differs from the code that produced {folder}")
    return out
