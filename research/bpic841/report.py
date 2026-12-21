"""Aggregate-only study outputs. No application, subject, event or offer IDs."""

from research.bpic83.report import effect, summary
from v84 import benchmark, robustness

from .utility import CONTROLS, FOCUS, METHODS, RATES


def controls():
    expanded = robustness.extended_benchmark()
    for method in expanded["references"].values():
        method.pop("median_retrieval_ns")
        method.pop("median_prepared_ns")
    return {
        "initial": {
            "references": benchmark.references(),
            "privacy": benchmark.stress(),
        },
        "extended": expanded,
    }


def render(data, sample, counts, checks):
    split = "DEV · thăm dò" if data["split"] == "dev" else "D4 · lần chạy của chủ dự án"
    lines = [
        f"# BPIC 2017 · v8.4.1 · {split}",
        "",
        "E1–E4 dùng chung hồ sơ và quyết định kỹ thuật. E5–E6 là kiểm thử mô phỏng riêng. E7 cần dữ liệu người thật.",
        "",
    ]
    if data["split"] == "heldout":
        lines += [
            (
                f"Đã lấy mẫu {sample['sampled']} hồ sơ, đủ điều kiện {sample['eligible']}, "
                f"loại {sample['shifted_aliases_removed']} bản sao lệch thời gian, "
                f"phân tích {sample['evaluated_cases']} hồ sơ."
            ),
            "",
        ]
    lines += [
        "## E1–E3 · Chỉ báo kỹ thuật, mất dữ liệu và gợi ý liên kết",
        "",
        summary(data).split("\n", 1)[1].replace("\n## ", "\n### "),
        "",
        "## E4 · Giải thích khi người nhận chỉ được xem một phần sự kiện",
        "",
        f"{counts['stable']} cặp có quyết định nhị phân. Mỗi mức quyền lặp {len(counts['seeds'])} lần trên cùng hồ sơ.",
        "Mỗi lượt chỉ tính một lần. Cột chi phí đếm tổng số sự kiện được trình bày trong các bằng chứng.",
        "",
        "| Quyền | Cách chọn | Đủ bằng chứng | Chỉ trạng thái | Sự kiện | Lượt so sánh | Loại do giới hạn chung |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for rate in RATES:
        t = counts["rates"][str(rate)]["totals"]
        for m in METHODS:
            lines.append(
                f"| {rate}% | {m} | {t.get(m, 0)} | {t.get(m + '_status', 0)} | "
                f"{t.get(m + '_events', 0)} | {t.get('compared', 0)} | {t.get('limits', 0)} |"
            )
    lines += [
        "",
        f"Phân tích phụ định trước tại {FOCUS}% dùng alternative trừ fixed. Bootstrap ghép theo hồ sơ.",
        "",
    ]
    for rate in RATES:
        row = counts["rates"][str(rate)]
        t = row["totals"]
        for m in CONTROLS:
            value = row["paired"][m]
            lines.append(
                f"- {rate}% so với {m} có thêm {t.get('gain_' + m, 0)} và mất {t.get('loss_' + m, 0)} lượt. "
                f"Chênh lệch {effect(value['delta'], value['ci95'])}."
            )
        lines.append(
            f"- Nếu lọc trước tại {rate}%, {t['filter_changed']}/{t['filter_compared']} trạng thái thay đổi "
            f"trên cả 22 quy tắc. Có {t['filter_unavailable']} lượt thiếu toàn bộ sự kiện hiển thị."
        )
    lines += [
        "",
        "### Đối soát API tại 50% với seed 0",
        "",
        "| Vai trò hoặc tình huống | Đủ bằng chứng | Chỉ trạng thái | Từ chối |",
        "|---|---:|---:|---:|",
    ]
    for name, t in sorted(counts["roles"].items()):
        lines.append(
            f"| {name} | {t.get('exact', 0)} | {t.get('status', 0)} | {t.get('withheld', 0)} |"
        )
    lines += [
        "",
        (
            "Quyền được mô phỏng. Đã kiểm tra trường được phép, bằng chứng theo đặc tả và tính nhất quán của trạng thái. "
            "Log không cung cấp nhãn bí mật hoặc chính sách truy cập thực tế."
        ),
        "",
        "## E5 · Tham chiếu chéo trên tình huống xây dựng sẵn",
        "",
        "| Bộ | Phẳng | KG | SQL | Số tình huống |",
        "|---|---:|---:|---:|---:|",
    ]
    ref = checks["initial"]["references"]
    x = checks["extended"]["references"]
    lines += [
        f"| Gốc | {ref['flat']} | {ref['kg']} | {ref['sql']} | {ref['n']} |",
        f"| Mở rộng | {x['flat']['matched']} | {x['kg']['matched']} | {x['sql']['matched']} | {x['kg']['n']} |",
        "",
        "Chấm đồng thời hướng xử lý và tập nguồn. Hai bộ có tình huống liên quan. Không cộng mẫu số hoặc suy ra KG vượt SQL.",
        "",
        "## E6 · Rò thông tin qua chuỗi câu trả lời mô phỏng",
        "",
        "| Bộ | Phương pháp | Lượt | Đủ bằng chứng | Từ chối | Sai trạng thái | Thiếu căn cứ | Mất giá trị bí mật |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for batch in ("initial", "extended"):
        for method, t in sorted(checks[batch]["privacy"]["methods"].items()):
            lines.append(
                f"| {batch} | {method} | {t['answers']} | {t['exact']} | {t['denied']} | "
                f"{t['wrong_status']} | {t['unsupported_exact']} | {t['secret_lost']} |"
            )
    api = checks["extended"]["api"]
    lines += [
        "",
        (
            f"{api['runs']} lượt API, {api['prefixes']} tiền tố và {len(checks['extended']['grants'])} kiểm tra quyền. "
            "Tiêu chí mất giá trị bí mật chỉ có hiệu lực trong tập khả năng đã mô hình hóa."
        ),
        "",
        "## E7 · Nghiên cứu người duyệt",
        "",
        "Chấm riêng sau khi có nhãn độc lập. Báo cáo này không sử dụng phiếu người đọc hoặc suy ra hiệu quả với người thật.",
        "",
    ]
    return "\n".join(lines)
