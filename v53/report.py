"""Present scoped determinations separately from complete-case claims."""

from collections import Counter

from v52.report import retrieval_rows, table, write

from .benchmark import LOCAL, PRIMARY, STRICT


def ratio(x):
    return "—" if x is None else f"{x:.2%}"


def render(dest, bench, pairs, links):
    write(dest / "metrics.json", bench)
    write(dest / "links.json", links)
    table(dest / "ranking.csv", retrieval_rows(links))
    table(dest / "paired.csv", pairs)
    scenarios = bench["scenarios"]
    table(
        dest / "metrics.csv",
        (
            dict(scenario=name, scope=scope, method=method, **data)
            for name, row in scenarios.items()
            for scope in ("all", "affected")
            for method, data in row[scope].items()
        ),
    )
    table(
        dest / "by_rule.csv",
        (
            dict(rule=k, method=a, **v)
            for k, arms in bench["by_rule"].items()
            for a, v in arms.items()
        ),
    )
    table(
        dest / "review_costs.csv",
        (
            dict(
                scenario=name,
                scope=scope,
                **{
                    k: row["workload"][scope].get(k, 0)
                    for k in (
                        "applications",
                        "cases_to_review",
                        "pairs_to_review",
                        "inactive",
                        "conflicts",
                        "empty_traces",
                        "requests",
                        "documents",
                        "joint_cost",
                        "independent_cost",
                    )
                },
                **row["changes"][scope],
            )
            for name, row in scenarios.items()
            for scope in ("all", "affected")
        ),
    )
    clean = scenarios["clean"]
    load = clean["workload"]["all"]
    change = clean["changes"]["all"]
    lines = [
        "# BPIC 2017 · v5.3",
        "",
        f"{bench['cases']} hồ sơ, {bench['events']} sự kiện, {len(scenarios)} kịch bản và {bench['unique_views']} biến thể.",
        "",
        "## Log sạch",
        "",
        "| Phương pháp | Kết luận / Chấm được | Độ phủ | Sai / Kết luận | Tỷ lệ sai | Đúng / Chấm được |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, d in clean["all"].items():
        lines.append(
            f"| {name} | {d['decisions']}/{d['determinate']} | {ratio(d['coverage'])} | {d['wrong']}/{d['decisions']} | {ratio(d['inconsistency'])} | {ratio(d['correct_yield'])} |"
        )
    lines.extend(
        [
            "",
            "kg_evidence đánh giá các lần kích hoạt quan sát được. Kết luận ở mức này không bảo đảm log đầy đủ. kg_neuro_symbolic giữ tiêu chí chặt của v5.2. Tham chiếu kỹ thuật không xác nhận vi phạm pháp luật.",
            "",
            f"Trong {change['strict_withheld']} cặp v5.2 chưa kết luận, v5.3 thêm {change['newly_correct']} kết luận khớp và {change['newly_wrong']} kết luận lệch tham chiếu. Có {change['dropped_correct']} kết luận đúng bị giữ lại và {change['changed_claim']} kết luận đổi chiều.",
            "",
            f"Còn {change['new_withheld']} cặp chưa kết luận trong mẫu chấm. Trong đó {change['review_candidates']} cặp có kết luận khớp ở kg_observed. Đây là tín hiệu để rà soát, chưa chứng minh có thể tự động kết luận an toàn.",
            "",
            f"Trên toàn bộ đầu vào kể cả ngoài mẫu chấm, {load['cases_to_review']}/{load['applications']} hồ sơ có ít nhất một mục cần duyệt. Có {load['pairs_to_review']} cặp cần duyệt và {load['documents']} tài liệu sau gộp. Chi phí giả định giảm từ {load['independent_cost']} xuống {load['joint_cost']} trong cùng chính sách.",
            "",
            "## Phân tích độ nhạy khi loại R12 trên log sạch",
            "",
            "| Phương pháp | Sai tại R12 | Sai / Kết luận ở 21 quy tắc còn lại |",
            "|---|---:|---:|",
        ]
    )
    for method, d in clean["all"].items():
        r12 = bench["by_rule"]["R12"][method]
        lines.append(
            f"| {method} | {r12['wrong']} | {d['wrong'] - r12['wrong']}/{d['decisions'] - r12['decisions']} |"
        )
    lines.extend(
        [
            "",
            "## Nhóm chịu tác động",
            "",
            "Gộp các lượt của từng họ lỗi để mô tả. Một hồ sơ có thể đóng góp nhiều lượt. Xem paired.csv để đọc khoảng 95% lấy mẫu theo hồ sơ tại từng mức lỗi.",
            "",
            "| Lỗi | Phương pháp | Kết luận / Chấm được | Độ phủ | Sai / Kết luận | Tỷ lệ sai |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for fault in sorted({name.split("/")[0] for name in scenarios if name != "clean"}):
        for arm in ("github", "sql_object", "kg_observed", STRICT, LOCAL, PRIMARY):
            counts = Counter()
            for name, row in scenarios.items():
                if name.startswith(fault + "/"):
                    for field in ("decisions", "wrong", "determinate"):
                        counts[field] += row["affected"][arm][field]
            n, m, e = counts["determinate"], counts["decisions"], counts["wrong"]
            lines.append(
                f"| {fault} | {arm} | {m}/{n} | {ratio(m / n if n else None)} | {e}/{m} | {ratio(e / m if m else None)} |"
            )
    lines.extend(
        [
            "",
            "Điểm neural chỉ dùng để xếp hạng. Xem ranking.csv để so sánh với ứng viên gần nhất trên cùng truy vấn. Không suy ra thời gian làm việc thực tế từ chi phí giả định.",
            "",
        ]
    )
    (dest / "REPORT.md").write_bytes("\n".join(lines).encode())
