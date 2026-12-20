"""Offline queue and aggregate reporting. The client gets no gold or predictions of other arms."""

from collections import Counter, defaultdict
from pathlib import Path

from v5.graph import encode
from v52.report import write
from v54.engine import csv_file

from . import mapping


def queue_html(rows, meta, split):
    # Aggregate labels are for the report only. Reviewers see blind statistics.
    meta = {
        k: meta[k]
        for k in (
            "cases",
            "pairs",
            "tasks",
            "lookups",
            "independent_cost",
            "shared_cost",
        )
    }
    rules = mapping.describe()
    names = {k: rule["clause"] + " · " + rule["template"] for k, rule in rules.items()}
    payload = encode(
        {"rows": rows, "meta": meta, "split": split, "names": names, "mapping": rules}
    ).replace("<", "\\u003c")
    return (
        Path(__file__)
        .with_name("queue.html")
        .read_text(encoding="utf8")
        .replace("__DATA__", payload)
        .encode()
    )


def lookups(dest, queue):
    groups = defaultdict(list)
    for pair in queue:
        for t in pair["tasks"]:
            groups[t["lookup"]].append((pair, t))
    fields = [
        "lookup",
        "case_key",
        "source",
        "target",
        "cost",
        "rank",
        "activations",
        "requests",
    ]
    rows = []
    for k, group in groups.items():
        if len({(p["case_key"], t["source"], t["target"]) for p, t in group}) != 1:
            raise ValueError("Cross-object group")
        p, t = group[0]
        rows.append(
            {
                "lookup": k,
                "case_key": p["case_key"],
                "source": t["source"],
                "target": t["target"],
                "cost": max(b["cost"] for a, b in group),
                "rank": p["rank"],
                "activations": len(group),
                "requests": " | ".join(
                    a["rule"] + " @ " + str(b["anchor"]) for a, b in group
                ),
            }
        )
    csv_file(dest / "lookups.csv", fields, rows)


def render(dest, split, out, neural, fixtures):
    queue, meta, summary, simulations, docs = out
    (dest / "queue.html").write_bytes(queue_html(queue, meta["summary"], split))
    lookups(dest, queue)
    for file, content in [
        ("neural", neural),
        ("mapping", mapping.describe()),
        ("counterexamples", fixtures),
    ]:
        write(dest / (file + ".json"), content)
    u = meta["summary"]
    lines = [
        f"# BPIC 2017 · v5.5 · {split}",
        "",
        f"{meta['scenarios']} kịch bản, trong đó {meta['document_scenarios']} kịch bản kiểm tra chứng từ mô phỏng. {meta['views']} biến thể vết duy nhất.",
        "",
        f"[Hàng đợi](queue.html) có {u['pairs']} cặp chờ, {u['tasks']} yêu cầu và {u['lookups']} nhóm tra cứu trên {u['cases']} hồ sơ. Chi phí giả định giảm từ {u['independent_cost']} xuống {u['shared_cost']} đơn vị khi gộp nguồn.",
        "",
        f"Có {u['trace_alerts']} cảnh báo theo vết trong hàng đợi, gồm {u['trace_alerts_V']} nhãn V, {u['trace_alerts_S']} nhãn thỏa mãn và {u['trace_alerts_unscored']} cặp ngoài mẫu chấm. Các cảnh báo này vẫn chờ người duyệt.",
        "",
        "## Đối chiếu với nhãn kỹ thuật trên vết sạch",
        "",
        "| Mẫu | Phương pháp | Kết luận / Mẫu chấm | Sai | Phát hiện / V | V bị kết luận thỏa mãn | Báo nhầm |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for d in summary:
        if d["scope"] in ("clean", "legacy_stress", "extended_stress"):
            lines.append(
                f"| {d['scope']} | {d['method']} | {d['decisions']}/{d['determinate']} | {d['wrong']} | {d['detected']}/{d['V']} | {d['false_compliance']} | {d['false_flags']} |"
            )
    lines.extend(
        [
            "",
            "V là vi phạm theo phép kiểm tham chiếu. Các lượt gây lỗi lặp lại hồ sơ và chỉ tính phần bị tác động. Nhóm mở rộng gồm F10–12, F14–15 và F18. Không cộng các lượt này thành số người.",
            "",
            "## Nếu có xác nhận độc lập",
            "",
            "| Giả định trên log sạch | Kết luận | Khớp bổ sung | Lệch | Ngoài mẫu chấm |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for d in simulations:
        lines.append(
            f"| {d['assumption']} | {d['decisions']} | {d['recoverable_if_certified']} | {d['wrong']} | {d['unscored_claims']} |"
        )
    lines.extend(
        [
            "",
            "Các giả định mô phỏng xác nhận liên kết, xác nhận log đầy đủ trong từng phạm vi, hoặc cả hai. Chúng chưa được người thật chứng nhận và không cập nhật kết quả gốc.",
            "",
            "## Phản hồi mô phỏng",
            "",
        ]
    )
    checks = {}
    for name in ("F13", "F16", "F17"):
        stats = Counter()
        for d in docs:
            if d["scenario"].startswith(name + "/"):
                stats.update(
                    {k: v for k, v in d.items() if k not in ("scenario", "eligible")}
                )
        checks[name] = stats
        if name == "F17":
            lines.append(
                f"- F17 có {stats['both_resolved']}/{stats['tested']} lượt giải quyết được cả hai cặp, {stats['both_cited_still_pending']} lượt cùng trích dẫn nhưng còn thiếu dữ kiện khác."
            )
        else:
            lines.append(
                f"- {name} từ chối đúng lý do {stats['correct_rejection']}/{stats['tested']} lượt, chấp nhận ngoài dự kiến {stats['unexpected_acceptance']}."
            )
    restored = checks["F17"]
    tp = restored["both_resolved"] + restored["both_cited_still_pending"]
    fp = (
        checks["F13"]["unexpected_acceptance"]
        + checks["F16"]["unexpected_acceptance"]
        + restored["uncited"]
    )
    write(
        dest / "evidence.json",
        {
            "scope": "Synthetic dispatch, both citations required, pooled repeated probes",
            "valid_both_cited": tp,
            "invalid_or_uncited_accepted": fp,
            "evidence_precision": tp / (tp + fp) if tp + fp else None,
            "resolution_both": restored["both_resolved"] / restored["tested"]
            if restored["tested"]
            else None,
            "real_world_precision": None,
            "families": checks,
        },
    )
    lines.extend(
        [
            "",
            f"{len(fixtures)} phản ví dụ kỹ thuật có kỳ vọng viết trước. Chúng được tách khỏi chỉ số hồ sơ thật.",
        ]
    )
    if split == "dev":
        lines.extend(
            [
                "",
                "## Khôi phục liên kết trên dev",
                "",
                "Các truy vấn ẩn OfferID có nhiều ứng viên, cùng nhóm hồ sơ được giữ trong cùng fold. Kết quả chỉ dùng để so sánh xếp hạng.",
                "",
                "| Khung nhìn | Truy vấn | Recent đúng đầu | Logistic | MLP |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for horizon, item in neural["horizons"].items():
            focus = item["ambiguous"]
            m = focus["methods"]
            lines.append(
                f"| {horizon} | {focus['queries']} | {m['recent']['top1']:.1f} | {m['logistic']['top1']:.1f} | {m['mlp']['top1']:.1f} |"
            )
    lines.extend(
        [
            "",
            "[Theo loại lỗi](summary.csv) · [Theo quy tắc](by_rule.csv) · [Rủi ro và độ phủ](risk.csv) · [Ngân sách](budget.csv) · [Bằng chứng](documents.csv) · [Ánh xạ quy tắc](mapping.json)",
            "",
            "Chưa có nhãn chuyên gia trong bảng này. Các kết luận chỉ áp dụng cho chỉ báo kỹ thuật trong phạm vi đã nêu.",
            "",
        ]
    )
    (dest / "REPORT.md").write_bytes("\n".join(lines).encode())
