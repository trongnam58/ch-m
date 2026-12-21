"""Aggregate-only tables. Kept separate from the frozen v8.4.1 artifacts."""


def pct(x):
    return "—" if x is None else f"{100 * x:.2f}%"


def render(t):
    q = t["queue"]
    calls = t["api"]
    r = t["routing"]
    ctl = t["controls"]
    lines = [
        "# BPIC 2017 · v8.5 · Thử nghiệm phát triển",
        "",
        f"{q['cases']} hồ sơ dev. Chuẩn kỹ thuật nội bộ có chung đặc tả với một số bộ kiểm. D4 vẫn đóng.",
        "",
        "## Sàng lọc phản ví dụ",
        "",
        "B1 dùng bộ phân loại GitHub với AST có sẵn. B2 chỉ thay cách xét vòng đời W_Call after offers ở R12. B3 là SQL theo offer. B4 tách cờ sàng lọc và kết luận.",
        "",
        "| Nhánh | F1 sạch | F1 nhiễu chung | F1 mở rộng | Precision chung | Recall chung |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, k in (
        ("B1 GitHub", "github"),
        ("B2 GitHub cùng lifecycle R12", "github_lifecycle"),
        ("B3 SQL", "sql_object"),
        ("B4 sàng lọc", "screen"),
        ("KG theo log", "kg_trace"),
        ("Kết hợp thăm dò", "hybrid"),
    ):
        values = [
            ctl[scope]["methods"][k]["f1"] for scope in ("clean", "common", "extended")
        ]
        values.extend(
            ctl["common"]["methods"][k][col] for col in ("precision", "recall")
        )
        lines.append("| " + name + " | " + " | ".join(map(pct, values)) + " |")
    diff = ctl["common"]["screen_minus_lifecycle"]
    lines.extend(
        [
            "",
            f"Trên F1–F9, chênh lệch F1 sàng lọc trừ B2 là {100 * diff['delta']:+.2f} điểm phần trăm. Khoảng bootstrap 95% từ {100 * diff['ci95'][0]:+.2f} đến {100 * diff['ci95'][1]:+.2f} điểm.",
            "B2 là phân tích bổ sung sau khi xem dev. Các quy ước liên kết đối tượng vẫn có thể khác nhau.",
            "",
            "## Độ phủ và rủi ro khi tự kết luận",
            "",
            "Độ phủ lấy số kết luận chia số cặp chấm được. Rủi ro lấy số kết luận sai chia số đã kết luận trong tập chấm được. Dấu — là không có ước lượng.",
            "",
            "| Log | Phương pháp | Chấm được | Kết luận | Độ phủ | Sai | Rủi ro | Cho qua sai |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for scope in ("clean", "common"):
        measurements = {
            name: ctl[scope]["methods"][k]
            for name, k in (
                ("B1 GitHub", "github"),
                ("B2 GitHub chuẩn hóa", "github_lifecycle"),
                ("B3 SQL", "sql_object"),
                ("B4 quyết định", "decision"),
            )
        }
        measurements.update(sorted(t["shadow_only"][scope].items()))
        if scope == "clean":
            for k in ("B6_grouped", "B7_direct", "B8_verified", "shadow_agreement"):
                if t["methods"][k] is not None:
                    measurements[k] = t["methods"][k]
        for name, row in measurements.items():
            lines.append(
                f"| {scope} | {name} | {row['scorable'] if 'scorable' in row else ctl[scope]['determinate']} | "
                f"{row['decisions']} | {pct(row['coverage'])} | {row['wrong']} | "
                f"{pct(row.get('selective_risk', row.get('selective_error')))} | {row['false_compliance']} |"
            )
    lines.extend(
        [
            "",
            "B5_neural dùng dự đoán KG có neural trong sổ v5.3. Việc xếp hạng liên kết v8.3 được lưu riêng tại B5_link_ranking. Các nhánh đồng thuận và trace chỉ đo độ nhạy.",
            "B6 gom yêu cầu theo bằng chứng. B7 thay UNKNOWN bằng dự đoán trực tiếp trên mẫu trừu tượng khi có. B8 chỉ dùng đề xuất đã kiểm tra để hỗ trợ tra cứu. Chỉ chứng từ độc lập được xác minh mới cho phép xét lại quyết định.",
            "",
            "## Nhiệm vụ của người duyệt",
            "",
            f"{q['review_pairs']} cặp cần xem xét tạo ra {q['raw_requests']} yêu cầu. Sau khi gom đúng mục tiêu còn {q['grouped_requests']} lượt tra cứu, giảm {pct(1 - q['grouped_requests'] / q['raw_requests'])}.",
            f"Có thể xếp thành {q['source_batches']} nhóm hồ sơ × nguồn. Mỗi nhóm vẫn giữ từng yêu cầu và điều kiện riêng. Chưa đo thời gian của người thật.",
            "",
            "| Nguồn | Trước | Sau |",
            "|---|---:|---:|",
        ]
    )
    for k, v in sorted(t["sources"].items()):
        lines.append(f"| {k} | {v['before']} | {v['after']} |")
    lines.extend(
        [
            "",
            "### Ngân sách duyệt theo số hồ sơ",
            "",
            "B6 xếp theo số cờ, B8 dùng thêm gợi ý ưu tiên khi bằng số cờ. Nhánh model_first ưu tiên gợi ý rồi mới xét số cờ. Số cặp trong các hồ sơ được chọn có thể khác nhau.",
            "",
            "| Chính sách | Ngân sách | Hồ sơ | Cặp cần xem | Phản ví dụ tiếp cận | Recall |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for method, values in sorted(t["rank"].items()):
        if not calls["completed"] and method in {"B8_verified", "model_first"}:
            continue
        for level in ("10", "20", "30", "50", "100"):
            a = values[level]
            lines.append(
                f"| {method} | {level}% | {a['cases']} | {a['pairs']} | {a['reached']}/{a['positives']} | {pct(a['recall'])} |"
            )
    lines.extend(
        [
            "",
            "### Ngân sách bằng nhau theo số lượt tra cứu",
            "",
            "Một lượt là một yêu cầu sau khi gom, cùng trọng số. Chỉ tính cặp khi đã xếp lịch đủ mọi yêu cầu liên quan. Việc xếp lịch chưa chứng minh đã thu được bằng chứng.",
            "",
            "| Chính sách | Ngân sách | Lượt tra cứu | Hồ sơ | Cặp đủ lịch | Phản ví dụ đủ lịch | Recall |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for method, values in sorted(t["lookup_budget"].items()):
        for level in ("10", "20", "30", "50", "100"):
            a = values[level]
            lines.append(
                f"| {method} | {level}% | {a['tasks']} | {a['cases']} | {a['all_requests_scheduled']} | "
                f"{a['positive_pairs_scheduled']}/{a['positives']} | {pct(a['recall'])} |"
            )
    ties = t["ties"]
    lines += [
        "",
        f"Phân tích bổ sung sau khi xem dev. Với {ties['slots']} lượt tra cứu và {ties['draws']} lần thay đổi thứ tự phá hòa, fewest_first ưu tiên cặp cần ít lượt hơn khi bằng số cờ. Khoảng dưới đây chỉ phản ánh thứ tự phá hòa trên dev.",
        "",
    ]
    for method, row in sorted(ties["methods"].items()):
        lines.append(
            f"- {method} xếp đủ lịch trung bình cho {row['mean']:.2f} phản ví dụ. Phân vị 2,5% và 97,5% là {row['range95']}."
        )
    lines += ["", "## Mô hình và giới hạn bằng chứng", ""]
    if calls["completed"]:
        raw = t["raw_model_on_pending"]
        lines.extend(
            [
                f"{calls['model']} xử lý {calls['completed']} mẫu công khai, trong đó {len(t['used_patterns'])} mẫu xuất hiện trên dev. Mỗi mẫu chỉ được hỏi một lần, các lượt áp dụng lại phụ thuộc nhau.",
                f"Tổng token đầu vào {calls['cached_input_tokens']}, đầu ra {calls['cached_output_tokens']}. Thời gian yêu cầu cộng dồn {calls['api_ms']} ms. Chưa có hóa đơn thực tế. Chạy lại dùng bộ nhớ đệm.",
                f"Trong {r['pending']} cặp chờ, có {r['verified_routes']} gợi ý nguồn hợp lệ, {r['rejected_routes']} bị loại và {r['model_deferrals']} lượt mô hình không chọn nguồn.",
                f"Có {r['link_checks']} lượt gợi ý kiểm tra liên kết trước khi gom. Đã chặn {r['blocked_claims']} đề xuất kết luận chưa có xác nhận độc lập.",
                f"Trên {raw['scorable']} cặp chờ chấm được, mô hình tự kết luận {raw['decisions']} cặp, sai số có điều kiện {pct(raw['selective_risk'])}.",
                "Đây là gợi ý dựa trên mẫu và đồ thị con được truy xuất cục bộ. Không đánh giá việc gửi từng hồ sơ tới mô hình.",
            ]
        )
    else:
        lines.append("Chạy offline, không chấm LLM.")
    lines.extend(
        [
            "",
            "## Kịch bản giả định có chứng từ độc lập",
            "",
            "Các số dưới đây là khả năng thay đổi quyết định nếu nhận đủ xác nhận phù hợp. Chưa nhận chứng từ thật, không cộng vào độ phủ thực tế.",
            "",
        ]
    )
    for name in ("scope_only", "link_only", "both"):
        a = t["counterfactual_only"][name]
        lines.append(
            f"- {name} cho thêm {a['additional_if_confirmed']}/{a['of_eligible']} cặp có thể kết luận trong số cặp đang chờ và có chuẩn kỹ thuật."
        )
    lines.extend(["", f"Dấu dev v8.3 `{t['dev_manifest']}`.", ""])
    return "\n".join(lines)
