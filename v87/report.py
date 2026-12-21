"""Only aggregate, dev-labelled tables leave the study."""

from .study import PROFILES

LABELS = {
    "raw": "Log gốc",
    "links": "Chỉ liên kết",
    "calls": "Chỉ lịch sử cuộc gọi",
    "dispatch": "Chỉ lịch sử gửi",
    "scope": "Chỉ phạm vi",
    "scope_links": "Phạm vi và liên kết",
    "scope_links_calls": "Thêm lịch sử cuộc gọi",
    "combined": "Thêm cả lịch sử gửi",
}


def render(metrics):
    study = metrics["study"]
    raw = study["observed"]
    hypothetical = study["hypothetical_work"]
    checks = study["controls"]
    stress = metrics["replay"]
    lines = [
        "# BPIC 2017 · v8.7 · Kết quả thăm dò trên dev",
        "",
        f"{raw['cases']} hồ sơ, {raw['events']} sự kiện, 22 quy tắc. Chưa mở D4. Không gọi API mô hình.",
        "Các nhãn so sánh là chuẩn kỹ thuật nội bộ. Chúng không chứng minh vi phạm pháp luật.",
        "",
        "## Việc còn lại khi chỉ có log gốc",
        "",
        f"- Người duyệt còn {raw['manual_pairs']} cặp, gộp thành {raw['manual_lookups']} lượt tra trên {raw['manual_cases']} hồ sơ.",
        f"- Hệ thống còn phải tìm nguồn tài chính cho {raw['source_pairs']} cặp trên {raw['source_cases']} hồ sơ.",
        f"- Có {raw['overlapping_pairs']} cặp thuộc cả hai hàng. Tổng cộng còn {raw['pending_pairs']} cặp và {raw['no_remaining_work']} hồ sơ hết việc.",
        f"- Có {raw['binary_without_pending']} kết luận không còn yêu cầu rà soát. Có {raw['verified_export']} cặp qua cổng đối chiếu bản xuất.",
        "Tách hàng giúp phân công. Chưa đo thời gian hoặc chứng minh đã giảm tổng công việc.",
        "",
        "## Giả định từng nguồn chứng thực đầy đủ",
        "",
        "Mỗi dòng dùng cùng mẫu số. Mọi chứng thực bên ngoài ở đây đều là giả định. Cột cuối vẫn tính R06 chưa có chuẩn nhị phân.",
        "",
        "| Giả định | Cặp có kết luận | Tỷ lệ | Lệch chuẩn | Phản ví dụ | Hồ sơ đủ phần chấm | Hồ sơ hết UNKNOWN |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name in PROFILES:
        p = study["profiles"][name]
        rate = f"{p['binary'] / p['scorable']:.2%}".replace(".", ",")
        lines.append(
            f"| {LABELS[name]} | {p['binary']}/{p['scorable']} | {rate} | {p['errors']} | {p['counterexamples']} | {p['complete_scored_cases']} | {p['no_unknown_cases']} |"
        )
    pending = ", ".join(f"{k} ({n})" for k, n in sorted(study["residual"].items()))
    lines.extend(
        [
            "",
            f"Cặp có chuẩn còn thiếu kết luận theo kịch bản cuối gồm {pending}.",
            f"Vẫn còn {hypothetical['manual_lookups']} lượt tra thủ công và {hypothetical['source_pairs']} cặp chờ nguồn tài chính.",
            "",
            "## Tiềm năng đối soát tài chính",
            "",
            "Giả định mọi trường đủ điều kiện đều được nguồn độc lập xác nhận đúng, kèm thông tin xuất xứ. Mỗi nguồn có giá giả định một đơn vị. Chỉ đếm hồ sơ hết việc nếu cả hai hàng đều trống.",
            "",
            "| Nguồn | Cặp khớp trên log gốc | Hồ sơ xong tài chính | Sau các chứng thực giả định, xong tài chính | Sau tất cả giả định, hết việc |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    after = {tuple(t["rules"]): t for t in study["subscriptions_after"]}
    for t in study["subscriptions_before"]:
        later = after[tuple(t["rules"])]
        lines.append(
            f"| {', '.join(t['rules']) or 'Không thêm'} | {t['potential_pairs']} | {t['potential_finance_cases']} | {later['potential_finance_cases']} | {later['potential_cases_without_work']} |"
        )
    lines.extend(
        [
            "",
            "## Đánh đổi khi log bị thay đổi",
            "",
            f"{stress['scenarios']} kịch bản, {stress['unique_views']} biến thể phân biệt. Bản đối chiếu mô phỏng lấy trước khi gây nhiễu từ cùng log. So sánh bên dưới chỉ đo tính toàn vẹn trên các trường đã chọn, trước kiểm tra tài chính.",
            "Các lượt lặp cùng hồ sơ phụ thuộc nhau. Phương án tạm giữ mọi kết luận của bảy quy tắc rủi ro được chọn sau khi xem lỗi.",
            "",
            "| Nhóm | Chính sách | Kết luận giữ lại | Sai còn lại | Đúng bị tạm giữ |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for k, title in (
        ("clean", "Gốc"),
        ("common", "Nhiễu chung"),
        ("extended", "Mở rộng"),
    ):
        g = stress["groups"][k]
        lines.append(f"| {title} | Không đối chiếu | {g['base']} | {g['errors']} | 0 |")
        for prefix, name in (
            ("watched", "Tạm giữ cả 7 quy tắc"),
            ("whole", "Đối chiếu chung"),
            ("scoped", "Theo quy tắc"),
        ):
            lines.append(
                f"| {title} | {name} | {g[prefix + '_kept']} | {g[prefix + '_errors']} | {g[prefix + '_correct_deferred']} |"
            )
    lines.extend(
        [
            "",
            "## Kiểm tra giới hạn",
            "",
            f"- SQL và KG đồng ý trên {checks['matching_checks']} phép kiểm khả năng ghép thời gian. Chỉ đối chiếu bước ghép.",
            f"- Trong hai lịch sử có cùng phần quan sát, thêm cuộc gọi bị ẩn đảo {checks['call_reversed']}/{checks['call_checked']} kết quả R12. Thêm lần gửi bị ẩn đảo {checks['resend_reversed']}/{checks['resend_checked']} kết quả gửi.",
            f"- {len(metrics['synthetic'])} kịch bản giả lập về tài chính và cuộc gọi khớp kỳ vọng. Chưa có chứng từ tài chính độc lập thật.",
            "Các kết quả được dùng để thiết kế bộ lọc. Cần kiểm định trên mẫu độc lập trước khi đưa ra tuyên bố tổng quát.",
            "",
        ]
    )
    return "\n".join(lines)
