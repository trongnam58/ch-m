"""Build a separate aggregate report from existing, verified output files."""

import argparse
from html import escape

from v52.publication import publish
from v83 import release

from .figures import draw, percent
from .inputs import RESULTS, SOURCE, read, verified
from .tables import export_tables, loss_totals


def effect(value, ci):
    if value is None:
        return "Không xác định"
    point = f"{value * 100:+.2f} điểm %"
    if ci is None:
        return point + " · chưa có khoảng ước lượng"
    return point + f" · KTC 95% [{ci[0] * 100:+.2f}, {ci[1] * 100:+.2f}]"


def summary(data):
    s, b, e = data["stress"], data["summary"], data["edges"]
    section = s["bootstrap"]["common"]["delta_f1"]
    primary = section["screen_minus_flag"]
    ci = primary["ci95"]
    stats = b["stats"]
    neural = e["groups"]["one_ambiguous"]
    comparison = neural["mlp_minus_recent"] or {}
    result = "Chưa có đủ dữ liệu để ước lượng mức thay đổi."
    if ci:
        result = (
            "Khoảng ước lượng nằm trên 0, ủng hộ mức tăng trong phạm vi đã chấm."
            if ci[0] > 0
            else "Khoảng ước lượng nằm dưới 0, cho thấy mức giảm trong phạm vi đã chấm."
            if ci[1] < 0
            else "Khoảng ước lượng chứa 0, chưa đủ căn cứ kết luận tăng."
        )
    name = "DEV · Thăm dò" if data["split"] == "dev" else "D4 · Sau lần chạy chính thức"
    lines = [
        f"# BPIC 2017 · v8.3 · {name}",
        "",
        f"{b['cases']} hồ sơ, {b['events']} sự kiện, {stats['pairs']} cặp hồ sơ × quy tắc.",
        "Chỉ báo trên nhật ký dùng chuẩn nội bộ. Không có phán quyết pháp lý độc lập.",
        "",
        "## Sàng lọc",
        "",
        f"Chênh lệch F1 giữa screen và flag trên F1–F9 là {effect(primary['delta'], ci)}. {result}",
        f"{s['common']['case_visits']} lượt hồ sơ chịu tác động, {s['common']['applications']} hồ sơ riêng biệt, {s['common']['determinate']} cặp có nhãn xác định tính cả lặp.",
        "",
        "| Phương pháp | F1 sạch | F1 nhóm chung | F1 mở rộng | Precision chung | Recall chung |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for k in (
        "flag",
        "screen",
        "github",
        "kg_trace",
        "sql_object",
        "decision",
        "hybrid",
    ):
        rates = [s[g]["methods"][k]["f1"] for g in ("clean", "common", "extended")]
        rates.extend(s["common"]["methods"][k][f] for f in ("precision", "recall"))
        lines.append("| " + k + " | " + " | ".join(map(percent, rates)) + " |")
    lines += [
        "",
        "GitHub là bộ phân loại với AST có sẵn. Hybrid là phân tích thăm dò. Decision chỉ tính kết luận tự động.",
        "Hai nhóm nhiễu dùng các lượt có thể lặp giữa nhiều kịch bản. Không lấy tỷ lệ này làm tần suất lỗi ngoài thực tế.",
        "",
    ]
    for k in ("github", "kg_trace", "sql_object"):
        comp = section["screen_minus_" + k]
        lines.append(
            f"- So với {k}, chênh lệch F1 là {effect(comp['delta'], comp['ci95'])}."
        )
    for key in ("without_R12", "without_R15", "without_R12_R15"):
        sample = s["sensitivity"][key]["methods"]
        vals = ", ".join(
            k + " " + percent(sample[k]["f1"])
            for k in ("screen", "flag", "github", "sql_object")
        )
        lines.append(
            f"- Khi loại {key[8:].replace('_', ' và ')}, F1 theo từng nhánh là {vals}."
        )
    clean = s["clean"]["methods"]["decision"]
    lines += [
        "",
        "## Kết luận, chứng nhận và đối soát",
        "",
        f"Kết luận nhị phân trên toàn bộ log sạch đạt {stats['decisive']}/{stats['pairs']} ({percent(stats['decisive'] / stats['pairs'])}).",
        f"Độ phủ trong {s['clean']['determinate']} cặp có tham chiếu xác định đạt {percent(clean['coverage'])}. Sai số trong số đã kết luận là {percent(clean['selective_error'])}.",
        f"{stats['screened']} cờ, {stats['violation']} kết luận vi phạm kỹ thuật tự động, {stats['certified']} chứng nhận.",
        f"{stats['review']} cặp cần theo dõi, {stats['priced']} có giá tra cứu, {stats['financial']} cần xác nhận nguồn và {stats['overlap']} thuộc cả hai nhóm.",
        "",
        "## Đề xuất liên kết",
        "",
        f"Với {neural['queries']} lượt mơ hồ thuộc {neural['applications']} hồ sơ, chênh lệch Top-1 sau lọc của MLP so với gần nhất là {effect(comparison.get('difference'), comparison.get('percentile_95'))}.",
        "Chain chỉ là phép thử phụ vì cách che dùng đáp án. Gợi ý cần đối chiếu độc lập.",
        "",
        "| Kiểu mất | Phương án | Lượt | Đúng | Sai | Từ chối |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for item in loss_totals(e):
        if item["partition"] == "all":
            lines.append(
                "| "
                + " | ".join(
                    str(item[k])
                    for k in ("mode", "method", "visits", "correct", "wrong", "abstain")
                )
                + " |"
            )
    lines += [
        "",
        "## Phạm vi diễn giải",
        "",
        "Đo sàng lọc, xác minh bằng chứng và xếp hạng liên kết riêng. Không gán hiệu quả của cờ cho MLP.",
        "Chưa thể suy ra hiệu quả hỗ trợ con người từ chi phí mô phỏng. Pilot được phân tích riêng.",
        "Ô trống hoặc dấu — thể hiện chỉ số không xác định. Các tỷ lệ trong CSV dùng thang 0–1, trừ cột tỷ lệ ghi rõ đơn vị phần trăm.",
        "",
        f"Dấu đầu ra gốc `{data['manifest']}`.",
        "",
    ]
    return "\n".join(lines)


def _save(folder, data):
    export_tables(folder, data)
    draw(folder, data)
    (folder / "SUMMARY.md").write_text(summary(data), encoding="utf-8", newline="\n")
    files = {p.name: release.digest(p) for p in sorted(folder.iterdir()) if p.is_file()}
    label = escape(data["split"].upper())
    anchors = "".join(
        f'<li><a href="{n}">{n}</a></li>' for n in files if n.endswith(".csv")
    )
    pictures = "".join(
        f'<figure><a href="{n[:-4]}.svg"><img alt="{n[:-4]}" src="{n}"></a></figure>'
        for n in files
        if n.endswith(".png")
    )
    page = f"""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>BPIC 2017 · {label}</title><style>body{{margin:auto;padding:32px 4%;max-width:1000px;background:#f3f6f9;color:#142f49;font:16px/1.55 system-ui}}h1{{letter-spacing:-.04em}}img{{width:100%}}figure{{margin:20px 0;background:white}}ul{{columns:2}}a{{color:#006758}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}</style>
    <h1>BPIC 2017 · {label}</h1><p>Dữ liệu tổng hợp · v8.3 · <a href="figures.pdf">Tải năm hình PDF</a> · <a href="SUMMARY.md">Báo cáo</a></p>
    <p>Nhấn vào từng biểu đồ để xem bản vector. Tỷ lệ sàng lọc được tính trên tham chiếu kỹ thuật nội bộ.</p>
    {pictures}<h2>Bảng phân tích</h2><ul>{anchors}</ul></html>"""
    (folder / "index.html").write_text(page, encoding="utf8", newline="\n")
    files["index.html"] = release.digest(folder / "index.html")
    release.write(
        folder / "analysis.json",
        {
            "cohort": data["split"],
            "source_sha256": SOURCE,
            "manifest": data["manifest"],
            "files": files,
        },
    )


def export(split):
    data = verified(split)
    dest = RESULTS / split
    if dest.exists():
        receipt = read(dest / "analysis.json")
        expected = {
            p.name: release.digest(p)
            for p in dest.iterdir()
            if p.name != "analysis.json" and p.is_file()
        }
        if (
            receipt["manifest"] != data["manifest"]
            or receipt["files"] != expected
            or receipt["source_sha256"] != SOURCE
            or receipt["cohort"] != split
            or "index.html" not in expected
        ):
            raise ValueError(
                "Existing analysis changed. Keep a copy before exporting to a fresh directory."
            )
    else:
        with publish(dest) as folder:
            _save(folder, data)
    print(dest / "index.html")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "--completed-d4",
        action="store_true",
        help="Read only an already completed, signed-off output",
    )
    args = p.parse_args(argv)
    export("heldout" if args.completed_d4 else "dev")


if __name__ == "__main__":
    main()
