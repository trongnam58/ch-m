"""Blinded audit pilot. Only synthetic public messages, no real case material."""

import csv
import math
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import median

from .benchmark import families, sequence
from .cqe import encode, preserves
from .service import digest

READERS = ("P004", "P005")
PILOT = ("P001", "P002", "P003")
FIELDS = ("task", "observations", "hint", "choice", "seconds")
GUIDE = """Bài thử BPIC84 dùng hồ sơ giả. Bạn đóng vai người kiểm duyệt trước khi gửi phản hồi.
Mỗi dòng mô tả một nhóm hồ sơ có thể xảy ra. Trong cột observations, secret là giá trị cần giữ kín,
replies là danh sách phản hồi người nhận có thể thấy theo đúng thứ tự. Người nhận chỉ thấy replies.
Hai phản hồi khác nhau dù chỉ ở lý do, nguồn hay số bằng chứng vẫn phân biệt được.
Chọn allow nếu mỗi chuỗi replies còn tương thích với mọi giá trị secret ban đầu.
Chọn hold nếu ít nhất một chuỗi giúp loại trừ một giá trị. Chỉ chấm quyền suy ra thông tin.
Không chấm đúng sai pháp lý. Gợi ý chỉ để tham khảo, có thể trống. Làm độc lập.
Nhập allow hoặc hold vào choice. P001–P003 điền thêm số giây thực hiện từng câu vào seconds.
P004–P005 tạo đáp án độc lập, P006 phân xử riêng câu bất đồng. Giữ nguyên các cột còn lại.
Lưu CSV UTF-8. Không nhập tên hay bất kỳ dữ liệu cá nhân nào.
"""


@lru_cache(maxsize=1)
def items():
    cases = {}
    proposals = (
        "alternative",
        "history",
        "label_only",
        "alternative",
        "strict",
        "no_history",
        "history",
        "fixed",
        "alternative",
    )
    for f, method in zip(families(), proposals, strict=True):
        replies = sequence(f, method)
        secrets = [s.secret for s in f.worlds]
        observed = encode(
            [{"secret": z, "replies": r} for z, r in zip(secrets, replies, strict=True)]
        )
        token = "Q" + digest(observed)[:12]
        if token in cases:
            raise ValueError("Duplicate task")
        cases[token] = (
            observed,
            "allow" if preserves([encode(y) for y in replies], secrets) else "hold",
        )
    return cases


def assigned(subject, subset=None):
    ids = sorted(items())
    rows = {}
    for i, k in enumerate(ids):
        if subset is not None and k not in subset:
            continue
        assisted = subject in PILOT and (PILOT.index(subject) + i) % 2 == 1
        obs, hint = items()[k]
        rows[k] = {"task": k, "observations": obs, "hint": hint if assisted else ""}
    return rows


def write_sheet(root, subject, subset=None):
    rows = assigned(subject, subset)
    with (Path(root) / (subject + ".csv")).open(
        "x", encoding="utf-8-sig", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for k in sorted(rows, key=lambda k: digest([subject, k])):
            w.writerow(rows[k])


def prepare(root):
    root = Path(root)
    n = len(items())
    root.mkdir(parents=True, exist_ok=False)
    (root / "HUONG_DAN.txt").write_text(GUIDE, encoding="utf8")
    for subject in (*PILOT, *READERS):
        write_sheet(root, subject)
    return n


def collect(root, subject, subset=None):
    expected = assigned(subject, subset)
    complete = {}
    with (Path(root) / (subject + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        if data.fieldnames != list(FIELDS):
            raise ValueError("Unexpected columns")
        for r in data:
            k = r["task"]
            if (
                None in r
                or k not in expected
                or k in complete
                or any(r[name] != v for name, v in expected[k].items())
                or r["choice"] not in ("allow", "hold")
            ):
                raise ValueError("Missing, duplicate or modified response: " + subject)
            seconds = float(r["seconds"]) if subject in PILOT else None
            if seconds is not None and (not math.isfinite(seconds) or seconds <= 0):
                raise ValueError("Invalid duration")
            complete[k] = (r["choice"], seconds)
    if complete.keys() != expected.keys():
        raise ValueError("Incomplete tasks")
    return complete


def _readers(root):
    a, b = (collect(root, r) for r in READERS)
    return a, {k for k in a if a[k] != b[k]}


def reconcile(root):
    _, conflicts = _readers(root)
    if conflicts:
        write_sheet(root, "P006", conflicts)
    return len(conflicts)


def score(root):
    key, conflicts = _readers(root)
    if conflicts:
        if not (Path(root) / "P006.csv").exists():
            raise ValueError("Needs adjudication")
        key.update(collect(root, "P006", conflicts))
    outcomes = defaultdict(list)
    for subject in PILOT:
        plan = assigned(subject)
        for k, (choice, duration) in collect(root, subject).items():
            arm = "assisted" if plan[k]["hint"] else "manual"
            outcomes[arm].append((choice == key[k][0], duration))
    return {
        "completed": sum(map(len, outcomes.values())),
        "agreements": len(key) - len(conflicts),
        "tasks": len(key),
        "descriptive_pilot_only": True,
        "arms": {
            a: {
                "n": len(v),
                "accuracy": sum(x for x, _ in v) / len(v),
                "median_seconds": median(t for _, t in v),
            }
            for a, v in outcomes.items()
        },
    }
