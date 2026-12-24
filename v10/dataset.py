"""Loans from another source than dev, and what v9.0 learned on dev, each as a file that can be checked.

A CSV or JSONL file has one event per line. REQUIRED columns must be there; a value may be empty and is
then reported, never filled in. OPTIONAL columns feed single checks. Any other column is dropped. Other
column names are joined with a map {theirs: ours}. Every record carries the name of its source and the
SHA-256 of its file, so records of two sources never pass as one loan.

Nothing is learned from these loans. The patterns come from the file `python -m v10 model` writes from dev.
"""

import csv
import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import fields as slots
from pathlib import Path

from v90 import repair
from v90.base import rights
from v90.core.graph import ACT, CASE, LIFE, TIME, key
from v90.logic.invariants import Model

from . import files, intake

REQUIRED = (CASE, ACT, TIME, "EventID", "OfferID", LIFE, rights.RESOURCE)
OPTIONAL = (*sorted(intake.NUMBERS), "Selected", "case:ApplicationType", "case:LoanGoal")
WORDS = {"true": True, "false": False}


def _once(pairs: list[tuple[str, object]]) -> dict:
    if len(dict(pairs)) < len(pairs):
        raise ValueError("có trường ghi hai lần trong một bản ghi")
    return dict(pairs)


def _lines(path: Path) -> list[dict]:
    kind = path.suffix.lower()
    try:
        return _parsed(path, kind)
    except UnicodeDecodeError:
        raise ValueError(f"{path.name}: tệp không phải UTF-8") from None
    except csv.Error as error:
        raise ValueError(f"{path.name}: không đọc được CSV: {error}") from None


def _parsed(path: Path, kind: str) -> list[dict]:
    if kind == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            head, *rows = [r for r in csv.reader(f) if r] or [[]]
        if twice := [c for c, n in Counter(head).items() if n > 1]:
            raise ValueError(f"{path.name}: cột ghi hai lần: {', '.join(twice)}")
        # A comma left unquoted moves every cell after it, and nothing else would show it.
        if odd := next((n for n, r in enumerate(rows, 2) if len(r) != len(head)), None):
            raise ValueError(f"{path.name}: bản ghi ở dòng {odd} có số ô khác số cột")
        return [dict(zip(head, r, strict=True)) for r in rows]
    if kind == ".jsonl":
        try:
            rows = [
                json.loads(x, object_pairs_hook=_once)
                for x in path.read_text(encoding="utf-8-sig").splitlines()
                if x.strip()
            ]
        except json.JSONDecodeError as error:
            raise ValueError(f"{path.name}: không phải JSONL: {error}") from None
        if not all(isinstance(r, dict) for r in rows):
            raise ValueError(f"{path.name}: mỗi dòng phải là một bản ghi")
        if any(isinstance(v, dict | list) for r in rows for v in r.values()):
            raise ValueError(f"{path.name}: mỗi ô là một giá trị đơn, không phải danh sách hay đối tượng")
        return rows
    raise ValueError(f"{path.name}: chỉ nhận .csv hoặc .jsonl")


def _named(rows: Sequence[Mapping], names: Mapping[str, str]) -> list[dict]:
    """With our column names. Says which column is missing."""
    known, there = {*REQUIRED, *OPTIONAL}, {k for r in rows for k in r}
    if odd := [f"{a}={b}" for a, b in names.items() if a not in there or b not in known]:
        raise ValueError(f"Bảng ánh xạ có cột không tồn tại: {', '.join(odd)}")
    if len(set(names.values())) < len(names) or set(names.values()) & (there - names.keys()):
        raise ValueError("Bảng ánh xạ đưa hai cột vào cùng một trường")
    if gone := [c for c in REQUIRED if c not in {names.get(k, k) for k in there}]:
        raise ValueError(f"Thiếu cột bắt buộc: {', '.join(gone)}")
    return [{names.get(k, k): v for k, v in r.items() if names.get(k, k) in known} for r in rows]


def _value(name: str, value: object) -> object:
    """An empty cell is None. A number that cannot be read stays as it is, so that intake names it."""
    if intake.empty(value):
        return None
    if name in intake.NUMBERS:
        number = intake.number(value)
        return value if number is None else number
    if name == "Selected":
        return WORDS.get(str(value).strip().lower(), value)
    return value if isinstance(value, str) else str(value)


def read(path: Path, source: str, names: Mapping[str, str] | None = None) -> dict:
    """{source, version, cases, faults}. The records keep the order of the file."""
    if not source.strip():
        raise ValueError("Cần tên nguồn dữ liệu")
    rows = _named(_lines(path), names or {})
    if not rows:
        raise ValueError(f"{path.name}: không có bản ghi nào")
    if any(intake.empty(r.get(CASE)) or intake.empty(r.get(ACT)) for r in rows):
        raise ValueError(f"{path.name}: có dòng thiếu mã hồ sơ hoặc tên hoạt động")
    stamp = {"source": source, "version": hashlib.sha256(path.read_bytes()).hexdigest()}
    cases: dict[str, list] = {}
    for r in rows:
        row = {k: _value(k, v) for k, v in r.items()} | stamp
        cases.setdefault(row[CASE], []).append(row)
    found = [{"case": c, **f._asdict()} for c, rs in cases.items() for f in intake.faults(rs)]
    return {**stamp, "cases": cases, "faults": found, "shared": sorted(intake.shared(cases))}


def summary(made: Mapping, vocabulary: frozenset[str]) -> list[str]:
    rows = [r for rs in made["cases"].values() for r in rs]
    odd = sorted({r[ACT] for r in rows} - vocabulary)
    out = [f"{len(made['cases'])} hồ sơ, {len(rows)} bản ghi, nguồn {made['source']}."]
    out += [
        f"{n} bản ghi: {what} ({f})"
        for (what, f), n in Counter((x["what"], x["field"]) for x in made["faults"]).items()
    ]
    out += (
        [f"{len(made['shared'])} mã offer nằm ở nhiều hồ sơ, không dùng làm bằng chứng cho hồ sơ nào."]
        if made["shared"]
        else []
    )
    return out + ([f"Hoạt động mô hình chưa từng thấy: {', '.join(odd)}"] if odd else [])


def save(made: Mapping, folder: Path) -> Path:
    path = folder / "cases.json"
    if path.exists():
        raise ValueError(f"{path} đã có. Dùng thư mục khác cho lần nhập khác.")
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps({**made, "digest": key(made["cases"])}, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
    return path


def load(folder: Path) -> dict:
    path = folder / "cases.json"
    if not path.is_file():
        raise ValueError(f"{path} chưa có. Chạy `python -m v10 cases <tệp> --data <thư mục> --source <tên>`.")
    made = files.load(path, _cases)
    if made.get("digest") != key(made.get("cases")):
        raise ValueError(f"{path} đã bị sửa sau khi nhập. Nhập lại từ tệp gốc.")
    return made


def _cases(data: object) -> Mapping:
    made = files.mapping(data)
    for rows in files.mapping(made["cases"]).values():
        if not all(isinstance(files.mapping(r).get(k), str) for r in rows for k in (CASE, ACT)):
            raise ValueError("bản ghi thiếu mã hồ sơ hoặc tên hoạt động")
    return made


# --- what v9.0 learned on dev --------------------------------------------------------------


def _plain(x: object) -> object:
    if isinstance(x, frozenset):
        return {"set": sorted(map(_plain, x), key=repr)}
    return [_plain(v) for v in x] if isinstance(x, tuple) else x


def _back(x: object) -> object:
    if isinstance(x, dict):
        return frozenset(map(_back, x["set"]))
    return tuple(map(_back, x)) if isinstance(x, list) else x


def save_model(path: Path, model: Model, known: repair.Dependencies, learned_on: str) -> None:
    body = {
        "model": {f.name: _plain(getattr(model, f.name)) for f in slots(model)},
        "known": {k: _plain(v) for k, v in known._asdict().items()},
        "learned on": learned_on,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({**body, "digest": key(body)}, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def load_model(path: Path) -> tuple[Model, repair.Dependencies]:
    if not path.is_file():
        raise ValueError(f"{path} chưa có. Chạy `python -m v10 model` một lần, trên máy có dữ liệu dev.")
    data = files.load(path, lambda d: dict(files.mapping(d)))
    if data.pop("digest", None) != key(data):
        raise ValueError(f"{path} đã bị sửa.")
    model, known = ({k: _back(v) for k, v in data[n].items()} for n in ("model", "known"))
    return Model(**model), repair.Dependencies(**known)
