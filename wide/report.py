"""The Vietnamese report of one part, built from metrics.json only."""

from collections.abc import Mapping

from v90.base.protocol import pct, span
from v90.base.report import num
from v90.protocol import BIT, EVERY, OLD, OURS

ARMS = {"sql": "SQL", OLD: "v8.9", OURS: "v9.0", BIT: "v9.0 và bộ kiểm"}
WHAT = {
    "clean": "log sạch, góc nhìn thiếu quyền và tám kiểu mất sự kiện",
    "errors": "lỗi F1–F18 và vi phạm cài thêm, tính theo lô 300 hồ sơ, cách sinh như lượt External",
}


def _table(head: list, rows: list) -> list[str]:
    return ["| " + " | ".join(map(str, r)) + " |" for r in (head, ["---"] * len(head), *rows)]


def _coverage(m: Mapping, group: str) -> list[str]:
    rows = []
    for scope, arms in m["methods"][group].items():
        cells = [f"{pct(arms[a]['coverage'], 1)} / {pct(arms[a]['risk'])}" for a in ARMS]
        ci = m["intervals"][group][scope].get(OURS, {})
        rows.append([EVERY[scope], num(arms[OURS]["pairs"]), *cells, span(ci.get("statement_risk"))])
    return _table(["Tình huống", "Số cặp", *ARMS.values(), "v9.0: KTC 95% tỉ lệ sai trên mọi câu"], rows)


def _rules(m: Mapping) -> list[str]:
    """Real violations only: planted ones say nothing about how often a rule is broken."""
    rows, broken = [], m["audit"]["broken_rules"]
    for code, scopes in m["rules"].items():
        whole, role = scopes["clean"][OURS], scopes["rights"][OURS]
        cells = [num(role[k]) for k in ("violations", "concluded", "wrong", "missed", "soothed")]
        rows.append(
            [code, "có" if code in broken else "chưa", num(whole["violations"]), num(whole["missed"]), *cells]
        )
    head = [
        "Quy tắc",
        "Dev có vi phạm",
        "Hồ sơ vi phạm (log sạch)",
        "trong đó v9.0 nói đạt hoặc không áp dụng",
    ]
    head += [
        "Thiếu quyền: cặp vi phạm",
        "kết luận",
        "sai",
        "vi phạm bị nói đạt hoặc không áp dụng",
        "bị nghiêng về đạt",
    ]
    return _table(head, rows)


def markdown(m: Mapping) -> str:
    part, n = m["audit"]["part"], num(m["audit"]["cases"])
    lines = [
        f"# v9.0 trên diện rộng: {n} hồ sơ BPIC 2017",
        "",
        (
            f"Đo {WHAT[part]}. Các hồ sơ này v9.0 chưa từng chấm; 1.000 hồ sơ của lượt External không tính vào. "
            "D4 bị loại theo mã hồ sơ trước khi đọc sự kiện. Vai trò lấy như lượt External; mô hình, bất biến và "
            "phụ thuộc lấy từ 125 hồ sơ dev."
        ),
        "",
        (
            "**Đây là kết quả mở rộng, không phải kiểm chứng độc lập:** các bản v6.0–v6.5 và v8.0 đã xử lý nhóm "
            "hồ sơ này ở dạng số gộp. Đáp án là SQL trên log sạch: chuẩn kỹ thuật, không phải kết luận pháp lý."
        ),
        "",
        "Mỗi ô là **độ phủ / tỉ lệ sai trong các kết luận**.",
        "",
        "## Tám quy tắc có vi phạm trong dev",
        "",
        *_coverage(m, "broken"),
        "",
        "## Đủ 21 quy tắc",
        "",
        *_coverage(m, "all"),
        "",
        f"## Tiêu chí, chốt ngày {m['fixed']}, trước khi chạy",
        "",
        *_table(
            ["", "Giả thuyết", "Tiêu chí của v9.0", "Đo được", "Kết quả"],
            [
                [c["key"], c["claim"], c["rule"], c["observed"], "đạt" if c["passed"] else "**không đạt**"]
                for c in m["checks"]
            ],
        ),
        "",
        (
            "Mỗi phần chỉ đo một số tình huống, nên tiêu chí chỉ xét các tình huống ghi ở cột Đo được. H8 và H9 "
            "không đo ở đây."
        ),
    ]
    if part == "clean":
        lines += ["", "## Vi phạm thật theo từng quy tắc", "", *_rules(m)]
    return "\n".join(lines) + "\n"
