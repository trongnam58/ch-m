"""
Đóng gói dự án để chạy trên Kaggle — GIỮ NGUYÊN TỪNG BYTE như máy này (không lấy từ GitHub: Windows có CRLF nên dấu
code / dấu dữ liệu sẽ khác nếu kéo từ git về Linux).

Đưa vào zip: src/, scripts/, data/processed/, data/review/, data/interim/bpic2018_*.parquet, requirements.txt.
KHÔNG đưa: .env (và mọi .env.*), results/, .git/, __pycache__, file tạm.
Tự kiểm: (1) không file nào tên .env; (2) không chuỗi nào giống key API (csk-, gsk_, sk-…); (3) dấu code của bản đóng
gói = dấu code của lần chạy chính thức.

Chạy (ở thư mục dự án):  C:\\Users\\hayab\\.venvs\\nsai-compliance\\Scripts\\python.exe tools\\kaggle\\pack_for_kaggle.py
Ghi:  C:\\Users\\hayab\\nsai_kaggle\\nsai_project.zip   (ngoài OneDrive)
"""

import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(r"C:\Users\hayab\nsai_kaggle\nsai_project.zip")
EXPECTED_CODE_SHA = "199640a02cf180d2"  # dấu code của lần chạy chính thức (docs/V2_DANG_KY_TRUOC.md)
INCLUDE_DIRS = ["src", "scripts", "data/processed", "data/review"]
INCLUDE_FILES = ["requirements.txt", "data/interim/bpic2018_events.parquet", "data/interim/bpic2018_cases.parquet"]
SKIP_PARTS = {"__pycache__", ".git", "results", ".ruff_cache", ".pytest_cache"}
SECRET = re.compile(rb"(csk-[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,})")


def files_to_pack() -> list:
    out = []
    for d in INCLUDE_DIRS:
        for p in sorted((ROOT / d).rglob("*")):
            if p.is_file() and not (SKIP_PARTS & set(p.relative_to(ROOT).parts)) and p.suffix not in (".pyc", ".tmp"):
                out.append(p)
    out += [ROOT / f for f in INCLUDE_FILES]
    return out


def code_sha(files: list) -> str:
    """Cùng thuật toán với src/evaluation/run_inputs.py::code_version (mọi .py trong src/ và scripts/)."""
    py = sorted(p for p in files if p.suffix == ".py" and p.relative_to(ROOT).parts[0] in ("src", "scripts"))
    h = hashlib.sha256()
    for p in py:
        h.update(p.relative_to(ROOT).as_posix().encode("utf-8") + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    files = files_to_pack()
    missing = [str(p) for p in files if not p.exists()]
    if missing:
        raise SystemExit(f"Thiếu file: {missing}")
    if any(p.name == ".env" or p.name.startswith(".env.") for p in files):
        raise SystemExit("DỪNG: có file .env trong danh sách đóng gói")
    leaks = [p.relative_to(ROOT).as_posix() for p in files if p.suffix != ".parquet" and SECRET.search(p.read_bytes())]
    if leaks:
        raise SystemExit(f"DỪNG: có chuỗi giống key API trong: {leaks}")
    sha = code_sha(files)
    if sha != EXPECTED_CODE_SHA:
        raise SystemExit(f"DỪNG: dấu code {sha} ≠ {EXPECTED_CODE_SHA} của lần chạy chính thức — code đã đổi?")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, "project/" + p.relative_to(ROOT).as_posix())
    size = OUT.stat().st_size / 1024 / 1024
    sys.stdout.write(f"OK: {len(files)} file, dấu code {sha} (khớp), không có .env, không có chuỗi giống key.\n"
                     f"Đã ghi {OUT} ({size:.1f} MB). Tải file này lên Kaggle làm Dataset (Private).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
