"""Render the local review client with a strictly label-free data payload."""

from pathlib import Path

from v5.graph import catalog, encode
from v52.report import write

TEMPLATE = Path(__file__).with_name("queue.html")


def queue_html(rows, meta, split):
    names = {
        k: " · ".join(
            [rule.template, rule.a] + ([rule.b] if rule.b and rule.b != rule.a else [])
        )
        for k, rule in catalog().items()
    }
    payload = encode(
        {"rows": rows, "meta": meta, "split": split, "names": names}
    ).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf8").replace("__DATA__", payload).encode()


def render(dest, split, summary, scores, budget, mlp):
    write(dest / "neural.json", mlp)
    lines = [
        "# BPIC 2017 · v5.4 · " + split,
        "",
        f"{summary['pairs']} cặp chờ trên {summary['cases']} hồ sơ. Mỗi cặp giữ nguyên kết luận của v5.3.",
        f"Có {summary['tiers'][0]} cặp có manh mối, {summary['tiers'][1]} cảnh báo còn lại trên log và {summary['tiers'][2]} cặp khác.",
        f"Riêng các cặp thiếu bằng chứng dương có {summary['missing_tasks']} lần kích hoạt và {summary['missing_lookups']} nhóm tra cứu giả định.",
        "",
        "[Mở hàng đợi](queue.html) · [Nhóm tra cứu](lookups.csv) · [Đối chiếu các bộ lọc](scores.csv) · [So sánh theo ngân sách](budget.csv)",
        "",
        "## Cặp có nhãn vi phạm kỹ thuật trong hàng đợi",
        "",
        "| Mẫu | Bộ lọc | Chọn V / V đang chờ | Chọn S / Tổng nhãn S | Chọn nhãn chưa xác định hoặc bất hoạt |",
        "|---|---|---:|---:|---:|",
    ]
    for row in scores:
        if row["scope"] in ("clean", "stress"):
            lines.append(
                f"| {row['scope']} | {row['method']} | {row['selected_V']}/{row['pending_V']} | {row['selected_S']}/{row['S']} | {row['selected_U'] + row['selected_OFF']} |"
            )
    lines += [
        "",
        "## Số lượt V dự kiến tìm được với cùng số cặp mở",
        "",
        "| Mẫu | Phần mở | Lượt mở | Theo vết | Kết hợp | Chênh lệch và khoảng 95% |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for b in budget:
        if b["method"] == "trace_first":
            lines.append(
                f"| {b['scope']} | {b['percent']}% | {b['reviewed_pairs']} | {b['expected_V']:.1f} | {b['expected_V'] + b['hybrid_minus_method']:.1f} | {b['hybrid_minus_method']:+.1f} [{b['low']:.1f}, {b['high']:.1f}] |"
            )
    if split == "dev":
        lines += [
            "",
            "## Xếp hạng MLP ngoài mẫu theo nhóm hồ sơ trên dev",
            "",
            "Cùng số chỗ trong từng fold. Đối chứng này có thể khác bảng toàn cục ở trên. MLP chỉ dùng cho so sánh ngoại tuyến.",
            "Ba đối chứng bổ sung sau khi xem thử dev gồm hồi quy logistic chỉ dùng mã quy tắc, logistic đủ đặc trưng và MLP bỏ mã quy tắc.",
            "",
            "| Mẫu | Phần mở | Lượt mở | Kết hợp | Chỉ mã luật | Logistic | MLP bỏ mã luật | MLP | MLP trừ logistic |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for name in ("clean", "stress"):
            for pct, b in mlp[name].items():
                cols = [
                    f"{b[k]['hits']:.1f}"
                    for k in (
                        "context_then_trace",
                        "rule_only",
                        "logistic",
                        "mlp_no_rule",
                        "mlp",
                    )
                ]
                lines.append(
                    f"| {name} | {pct}% | {b['slots']} | "
                    + " | ".join(cols)
                    + f" | {b['mlp_minus_logistic']:+.1f} |"
                )
    lines += [
        "",
        "V là nhãn kỹ thuật theo vết sạch. Một hồ sơ có thể xuất hiện ở nhiều kịch bản. Chỉ dùng nhóm bị tác động khi tổng hợp stress. Gộp nguồn để tra cứu vẫn giữ từng lần kích hoạt riêng. Không suy ra vi phạm pháp luật hoặc số giờ tiết kiệm từ bảng trên.",
        "",
    ]
    (dest / "REPORT.md").write_bytes("\n".join(lines).encode())
