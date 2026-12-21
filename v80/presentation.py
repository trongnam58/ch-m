"""Local research dashboard for the data custodian. No executable model content."""

from pathlib import Path

from v5.graph import encode

from .explain import policy_context


def dashboard(packets, split):
    rows = []
    catalog = {}
    for i, p in enumerate(packets, 1):
        for code, f in p["findings"].items():
            if code not in catalog:
                catalog[code] = policy_context(code)
            rows.append(
                {
                    "application": f"HS{i:04}",
                    "rule": code,
                    "decision": f["decision"],
                    "proof": f["proof_status"],
                    "trace": f["trace_flag"],
                    "priority": f.get("priority"),
                    "review": sorted(
                        {t["action"] + " / " + t["source"] for t in f["requests"]}
                    ),
                    "paths": f.get("evidence", []),
                    "risk": f["alternative"],
                    "access": f["access"].get("minimum"),
                    "reasons": f["reasons"],
                }
            )
    data = encode(
        {"rows": rows, "policy": catalog, "split": split, "cases": len(packets)}
    )
    return (
        Path(__file__)
        .with_name("dashboard.html")
        .read_text(encoding="utf8")
        .replace(
            "__RECORDS__",
            data.replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("&", "\\u0026"),
        )
    )


def report(split, stats, scores, links, challenge):
    text = [
        "# BPIC2017 · v8.0 / " + split,
        "",
        "Đây là các chỉ báo kỹ thuật so với log sạch. Người duyệt xác minh bằng chứng và kết luận pháp lý riêng.",
        "",
        "[Mở bảng rà soát nội bộ](dashboard.html) · [Theo quy tắc](rules.csv) · [Đối chứng](methods.csv) · [Thử lỗi](stress.csv)",
        "",
        "| Phương pháp | Kết luận / mẫu chấm | Sai | Bắt được / cờ vi phạm | Vi phạm bị bỏ qua vì kết luận đạt |",
        "|---|---:|---:|---:|---:|",
    ]
    for a in scores:
        text.append(
            f"| {a['method']} | {a['decisions']} / {a['determinate']} | {a['wrong']} | {a['detected']} / {a['V']} | {a['false_compliance']} |"
        )
    q = stats["queue"]
    text.extend(
        [
            "",
            "## Phạm vi bằng chứng",
            "",
            f"- {stats['pairs']} cặp, {stats['inactive']} không kích hoạt, {stats['reference_scored']} có nhãn kỹ thuật xác định.",
            f"- {stats['stable']} chứng minh ổn định dưới giả định chèn thêm sự kiện nhất quán. {stats['changes_with_one_insertion']} kết quả thay đổi trong phép thử chèn một sự kiện.",
            f"- Với quyền P2 mô phỏng, {stats['direct_p2']} / {stats['recorded']} kết luận có đủ đường dẫn. {stats['one_more_event']} lượt sẽ đủ nếu được xem thêm một sự kiện phù hợp.",
            f"- {stats['flagged']} cảnh báo trong {stats['pending']} cặp chờ. {stats['explicit_action']} cặp có yêu cầu cụ thể ngoài rà soát chung.",
            f"- {q['tasks']} yêu cầu gộp thành {q['lookups']} tra cứu. Chi phí mô phỏng từ {q['independent_cost']} xuống {q['shared_cost']} đơn vị.",
            f"- {challenge['both_resolved']} / {challenge['attempts']} lượt khôi phục chứng từ mô phỏng F17 giải quyết cả R05 và R09. Các lượt có thể lặp hồ sơ.",
            "",
            "## Liên kết bị che",
            "",
            f"Che lần lượt từng cạnh. Có {links['queries']} truy vấn, {links['ambiguous']} còn nhiều ứng viên hợp lệ. Chỉ dùng lịch sử trước mốc truy vấn.",
            "",
            "| Phương pháp | Đúng đầu tiên | Đúng trên nhóm mơ hồ | Gợi ý sai cấu trúc |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, a in links["arms"].items():
        text.append(
            f"| {name} | {a['hit']} | {a['ambiguous_hits']} | {a['infeasible']} |"
        )
    text.extend(
        [
            "",
            "Không dùng thứ hạng để tự điền OfferID. Độ phủ kết luận, chứng minh, quyền xem và khôi phục có mẫu số riêng.",
            "Tập 300 mẫu chỉ dùng đối chiếu hồi cứu. Chưa có phép đo thời gian tiết kiệm từ người duyệt thật.",
            "",
        ]
    )
    return "\n".join(text)
