"""Vector and raster figures for technical results, with denominators in captions."""

import math

from matplotlib import rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter

from .tables import loss_totals

NAVY = "#142F49"
TEAL = "#007667"
ORANGE = "#BC4B21"
BLUE = "#3158A4"
GRAY = "#607183"


def percent(v):
    return "—" if v is None else f"{v:.2%}"


def panel(title, subtitle, split):
    f = Figure(figsize=(10.8, 6.2), facecolor="white")
    f.text(
        0.065,
        0.939,
        "BPIC 2017    /    V8.3    /    " + split.upper(),
        size=10,
        color=TEAL,
        weight="bold",
    )
    f.text(0.065, 0.858, title, size=19, color=NAVY, weight="bold")
    f.text(0.065, 0.806, subtitle, size=11, color=GRAY)
    return f


def axes(f, x=0.12, width=0.81, horizontal=False):
    a = f.add_axes([x, 0.225, width, 0.489])
    a.set_axisbelow(True)
    a.tick_params(axis="both", colors=NAVY, labelsize=10, length=0, pad=9)
    a.spines[:].set_visible(False)
    a.grid(axis="x" if horizontal else "y", color="#DFE7ED")
    return a


def paths(a, x, series):
    for name, values, color, marker, style in series:
        a.plot(
            x,
            [v if v is not None else math.nan for v in values],
            label=name,
            marker=marker,
            linestyle=style,
            linewidth=2.3,
            markersize=7,
            color=color,
        )
    a.legend(
        loc="lower left",
        bbox_to_anchor=(-0.01, 1.02),
        frameon=False,
        ncol=len(series),
        fontsize=10,
        borderaxespad=0,
    )
    a.set_ylim(0, 1)
    a.set_xticks(x, [f"{k}%" for k in x])
    a.yaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))


def caption(f, text):
    f.text(0.065, 0.063, text, size=10, color=GRAY, linespacing=1.4)


def figures(d):
    s, e, b, split = d["stress"], d["edges"], d["summary"], d["split"]
    rates = sorted(e["rates"])
    series = (
        ("screen", "Sàng lọc", TEAL, "o", "-"),
        ("flag", "Cờ cũ", GRAY, "v", ":"),
        ("sql_object", "SQL theo offer", BLUE, "s", "--"),
        ("github", "GitHub · bộ phân loại", ORANGE, "^", "-."),
    )
    f = panel(
        "F1 sàng lọc theo mức nhiễu",
        "Nhóm F1–F9  ·  3 seed  ·  Chấm trên cặp có nhãn kỹ thuật xác định",
        split,
    )
    a = axes(f)
    paths(
        a,
        rates,
        [
            (
                label,
                [
                    s["strata"]["rates"]["common"][str(r)]["methods"][k]["f1"]
                    for r in rates
                ],
                c,
                m,
                l,
            )
            for k, label, c, m, l in series
        ],
    )
    caption(
        f,
        "Trục ngang là mức nhiễu danh nghĩa. Một hồ sơ có thể xuất hiện nhiều lần.\nGitHub dùng quy tắc cho sẵn. Các phương pháp có thể khác nhau về phạm vi kiểm tra.",
    )
    yield "01_screening", f

    f = panel(
        "Mức thay đổi F1 khi sàng lọc",
        "Sàng lọc trừ từng đối chứng  ·  Khoảng bootstrap 95% theo hồ sơ  ·  Đơn vị điểm phần trăm",
        split,
    )
    a = axes(f, 0.25, 0.55, True)
    estimates = s["bootstrap"]["common"]["delta_f1"]
    pairs = [
        ("flag", "Cờ cũ · chính"),
        ("github", "GitHub"),
        ("kg_trace", "KG theo log"),
        ("sql_object", "SQL theo offer"),
    ]
    a.axvline(0, color=GRAY, linewidth=1)
    for y, (code, _) in enumerate(pairs):
        result = estimates["screen_minus_" + code]
        delta, ci = result["delta"], result["ci95"]
        if delta is None:
            continue
        if ci is not None:
            a.plot([100 * x for x in ci], [y, y], color=BLUE, lw=2)
        a.scatter(delta * 100, y, color=TEAL if y == 0 else NAVY, s=65, zorder=3)
        a.text(
            1.04,
            y,
            f"{delta * 100:+.2f}",
            transform=a.get_yaxis_transform(),
            va="center",
            color=NAVY,
        )
    a.set_yticks(range(4), [label for _, label in pairs])
    a.set_ylim(3.55, -0.55)
    a.margins(x=0.12)
    caption(
        f,
        "Giá trị dương nghiêng về sàng lọc. Điểm thể hiện chênh lệch quan sát được.\nChỉ so sánh với cờ cũ là phép đo chính. Các đối chứng còn lại dùng để phân tích bổ sung.",
    )
    yield "02_differences", f

    f = panel(
        "Xếp hạng liên kết trước ngưỡng từ chối",
        "Vị trí đầu đúng khi che một liên kết  ·  Cùng các sự kiện trước thời điểm truy vấn",
        split,
    )
    a = axes(f, 0.245, 0.67, True)
    ranking = [
        ("raw_recent", "Gần nhất"),
        ("raw_mlp", "MLP"),
        ("recent", "Lọc + gần nhất"),
        ("mlp", "Lọc + MLP"),
        ("min_degree", "Lọc + ít liên kết"),
    ]
    for i, (name, label) in enumerate(
        (("one", "Toàn bộ"), ("one_ambiguous", "Nhiều ứng viên sau lọc"))
    ):
        g = e["groups"][name]
        n = g["queries"]
        vals = [g["arms"][k]["correct"] / n if n else math.nan for k, _ in ranking]
        a.barh(
            [j - 0.165 + i * 0.33 for j in range(len(vals))],
            vals,
            height=0.29,
            color=(BLUE, TEAL)[i],
            label=f"{label} (n={n})",
        )
    a.set_yticks(range(5), [k for _, k in ranking])
    a.invert_yaxis()
    a.set_xlim(0, 1)
    a.xaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    a.legend(
        loc="lower left",
        bbox_to_anchor=(0, 1.02),
        ncol=2,
        frameon=False,
        borderaxespad=0,
    )
    caption(
        f,
        "Một ứng viên khả thi duy nhất được chọn bằng quy tắc. MLP chỉ xếp hạng sau lọc khi còn nhiều ứng viên.\nĐộ đúng ở đây so với OfferID đã ghi, chưa xác nhận được chủ thể thực tế.",
    )
    yield "03_ranking", f

    f = panel(
        "Ảnh hưởng của việc hoãn đề xuất",
        "Thay đổi so với v8.2  ·  Đề xuất đầu tiên  ·  Cộng lượt của 5 mức nhiễu và 3 seed",
        split,
    )
    a = axes(f, 0.265, 0.65, True)
    totals = {
        (r["mode"], r["method"]): r for r in loss_totals(e) if r["partition"] == "all"
    }
    names = [
        ("owner", "Thiếu mã liên kết"),
        ("origin", "Thiếu lần tạo"),
        ("mixed", "Hai loại độc lập"),
        ("joint", "Mất cả dấu vết"),
    ]
    for i, (field, label, c) in enumerate(
        (
            ("wrong", "Đề xuất sai được tránh", TEAL),
            ("correct", "Đề xuất đúng bị hoãn", ORANGE),
        )
    ):
        values = [
            totals[k, "v82"][field] - totals[k, "possible_orphan"][field]
            for k, _ in names
        ]
        bars = a.barh(
            [j - 0.16 + i * 0.32 for j in range(4)],
            values,
            height=0.28,
            label=label,
            color=c,
        )
        a.bar_label(bars, padding=4, color=c, fontsize=10)
    a.set_yticks(range(4), [title for _, title in names])
    a.invert_yaxis()
    a.margins(x=0.18)
    a.legend(
        loc="lower left",
        bbox_to_anchor=(-0.03, 1.02),
        frameon=False,
        ncol=2,
        borderaxespad=0,
    )
    caption(
        f,
        "Đơn vị là lượt truy vấn lặp, không phải số hồ sơ. Cần đọc cả hai loại thay đổi.\nKhông còn dấu vết của một offer thì bộ lọc có thể không phát hiện được việc thiếu nguồn.",
    )
    yield "04_deferrals", f

    f = panel(
        "Tra cứu giả lập theo ngân sách",
        "Tỷ lệ phản ví dụ kỹ thuật có đủ lượt tra cứu trên cùng tập công việc được định giá",
        split,
    )
    a = axes(f)
    lines = []
    budgets = b["budgets"]
    denom = budgets["original"][-1]["technical_V"]
    for code, label, c, m, l in (
        ("original", "Lịch cũ", GRAY, "v", ":"),
        ("priority", "Ưu tiên", TEAL, "o", "-"),
        ("reserve10", "Dự phòng 10%", BLUE, "s", "--"),
    ):
        lines.append(
            (
                label,
                [x["technical_V"] / denom if denom else None for x in budgets[code]],
                c,
                m,
                l,
            )
        )
    paths(a, [x["percent"] for x in budgets["original"]], lines)
    caption(
        f,
        f"Mẫu số là {denom} cặp có phản ví dụ khi dùng toàn bộ ngân sách. Chỉ tính lượt tra cứu mô phỏng.\nYêu cầu đang chờ xác minh nguồn được theo dõi riêng. Không suy ra thời gian tiết kiệm của người thật.",
    )
    yield "05_budget", f


def draw(out, data):
    with (
        rc_context(
            {
                "font.family": "DejaVu Sans",
                "pdf.fonttype": 42,
                "svg.fonttype": "path",
                "svg.hashsalt": "BPIC83",
                "axes.unicode_minus": True,
            }
        ),
        PdfPages(
            out / "figures.pdf",
            metadata={
                "CreationDate": None,
                "Title": "BPIC 2017 / v8.3 / " + data["split"],
            },
        ) as pdf,
    ):
        for name, f in figures(data):
            pdf.savefig(f)
            f.savefig(out / (name + ".svg"), metadata={"Date": None})
            f.savefig(out / (name + ".png"), dpi=180)
            f.clear()
