"""Gỡ từng bản sửa của lần phản biện thứ hai (P) và của phiên độc lập ĐL01 (A đến E) rồi chạy kiểm thử của nó. Kiểm thử phải trượt khi bản sửa bị gỡ.

Từ thư mục gốc:  python -X utf8 -B research/iciit2027/handoff/bang-chung/go_sua.py

Mỗi lần gỡ làm trên một bản chép của v10 trong thư mục tạm. Mã thật không bị đụng tới. Dùng hồ sơ giả lập.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TESTS = ["v10/tests/test_second_look.py", "v10/tests/test_third_look.py"]
# mã lỗi: (tệp, đoạn đang có, đoạn trước khi sửa, từ khóa chọn kiểm thử, lỗi)
FIXES = {
    "P1": (
        "study.py",
        "[lawcheck.with_questions(c, no) for c in made]",
        "made",
        "the_question_is_put or refused_reading",
        "câu trả lời chính sách bị bỏ qua khi phiếu bác hoặc máy không nêu cách hiểu đó",
    ),
    "P2": (
        "lawcheck.py",
        "[*_guessed(view, check, taken), *_proof(view, check, taken, held)] if said == YES else []",
        "[*_guessed(view, check, taken), *p] if said == YES and (p := _proof(view, check, taken, held)) else []",
        "without_its_offer",
        "đã xem tài liệu thì mất luôn việc xác minh liên kết",
    ),
    "P3": (
        "lawcheck.py",
        "check.name in held and not check.shared",
        "check.name in held",
        "two_documents",
        "xem một tài liệu đóng luôn tài liệu của quy tắc khác",
    ),
    "P4": (
        "study.py",
        "if always or odd or partial else",
        "if rule.gaps else",
        "needs_a_document",
        "mệnh đề chưa thấy hoặc còn tranh chấp không sinh yêu cầu tài liệu",
    ),
    "P5": (
        "study.py",
        "and lawcheck.can_ask(code)",
        "",
        "does_not_replace",
        "quy tắc thế chỗ một kiểm tra có câu hỏi mà nó không đặt được",
    ),
    "P6": (
        "__main__.py",
        "    _answers()  # retires",
        "    # retires",
        "retires_the_answers",
        "rút duyệt, lập lại phiếu rồi duyệt lại thì câu trả lời cũ sống lại",
    ),
    "P7": (
        "usertest.py",
        "not (routed and may_route)",
        "not routed",
        "perfect_score",
        "chuyển mọi việc cho người khác không bị tính là bỏ sót",
    ),
    "P8": (
        "usertest.py",
        "[k for k, n in given.items() if n > 1]",
        "[]",
        "answers_a_task_once",
        "dòng trả lời trùng được đếm hai lần",
    ),
    "A1": (
        "study.py",
        "if support.get(a) == proofs.PARTIAL}",
        "if False}",
        "names_the_channel or same_offer",
        "một kênh chứng minh đủ che mất kênh chỉ chứng minh một phần",
    ),
    "A2": (
        "lawcheck.py",
        "check.partial.keys() | open_)",
        "check.partial.keys())",
        "policy_does_not_count",
        "kênh chưa được chính sách chấp nhận vẫn được coi là bằng chứng đủ",
    ),
    "B": (
        "desk.py",
        "if not out or not _called(d, view, code, answers):",
        "if not out or not _called(d, view, code, answers) or code in held:",
        "until_somebody_settles",
        "xem tài liệu làm mất cảnh báo phạm vi",
    ),
    "C": (
        "usertest.py",
        "or not math.isfinite(minutes) or minutes < 0",
        "",
        "finite_number",
        "số phút âm hoặc vô hạn lọt vào thống kê",
    ),
    "D": (
        "usertest.py",
        "for p, n in groups.items() if n > 1",
        "for p, n in groups.items() if n > 9",
        "in_one_group",
        "một người nằm ở cả hai nhóm",
    ),
    "E": (
        "usertest.py",
        "    before = after(seen)\n",
        "    before = False\n",
        "changes_what_the_person_sees",
        "bản ghi đã hiện và không đổi được chấm là có ích",
    ),
}


def outcome(fault: str, undo: bool) -> str:
    name, now, before, chosen, _ = FIXES[fault]
    with tempfile.TemporaryDirectory(prefix="v10-go-") as home:
        shutil.copytree(ROOT / "v10", Path(home) / "v10", ignore=shutil.ignore_patterns("__pycache__"))
        path = Path(home) / "v10" / name
        text = path.read_text(encoding="utf-8")
        if text.count(now) != 1:
            raise SystemExit(f"{fault}: không thấy đúng một chỗ để gỡ trong {name}")
        if undo:
            path.write_text(text.replace(now, before), encoding="utf-8")
        env = os.environ | {"PYTHONPATH": os.pathsep.join((home, str(ROOT))), "OPENBLAS_NUM_THREADS": "1"}
        run = [sys.executable, "-X", "utf8", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no"]
        done = subprocess.run(
            [*run, "--rootdir", home, "-k", chosen, *TESTS],
            check=False,
            cwd=home,
            env=env,
            capture_output=True,
            text=True,
        )
    return done.stdout.strip().splitlines()[-1]


def main() -> int:
    jobs = [(f, undo) for f in FIXES for undo in (True, False)]
    with ThreadPoolExecutor(3) as pool:
        said = dict(zip(jobs, pool.map(lambda j: outcome(*j), jobs), strict=True))
    good = True
    for f, (*_, why) in FIXES.items():
        caught, kept = (
            "failed" in said[f, True],
            "failed" not in said[f, False] and "passed" in said[f, False],
        )
        good &= caught and kept
        print(f"{f} · {why}\n    gỡ bản sửa: {said[f, True]}\n    giữ bản sửa: {said[f, False]}")
    print("Mọi kiểm thử bắt được lỗi của nó." if good else "CÓ KIỂM THỬ KHÔNG BẮT ĐƯỢC LỖI.")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
