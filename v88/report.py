"""Render metrics.json as REPORT.md and a risk-coverage figure. No computation of results."""

from pathlib import Path

FAMILIES = {
    "F1": "Xóa sự kiện",
    "F2": "Chuyển liên kết sang offer khác",
    "F3": "Đổi complete sang schedule",
    "F4": "Xóa mốc thời gian",
    "F5": "Xóa kỳ hạn khi tạo offer",
    "F6": "Lặp sự kiện, vòng đời mâu thuẫn",
    "F7": "Mất sự kiện, liên kết và thời gian",
    "F8": "Đổi liên kết chấp nhận và hoàn trả",
    "F9": "Đổi liên kết chấp nhận, xóa hoàn trả",
    "F10": "Đảo CreditScore",
    "F11": "Đảo MonthlyCost hoặc OfferedAmount",
    "F12": "Dời giờ cuộc gọi trước hồ sơ",
    "F14": "Lệch RequestedAmount trên A_Concept",
    "F15": "Xóa trọn một offer",
    "F18": "Tráo liên kết giữa hai offer",
}
LABELS = {
    "github": "GitHub (upstream)",
    "sql_object": "SQL closed world",
    "kg_trace": "KG trace",
    "sql_checked": "SQL + 3 checks",
    "v87": "v8.7 decisions",
    "abl_footprint": "Ablation: footprint refutation",
    "abl_checks_only": "Ablation: checks only",
    "abl_no_proven": "Ablation: no PROVEN tier",
    "v88_proven": "v8.8 PROVEN",
    "v88_checked": "v8.8 PROVEN + CHECKED",
    "v88": "v8.8 all tiers",
}
# Okabe-Ito order; marker shape is the secondary encoding.
STYLE = {
    "v88": ("#0072B2", "o"),
    "github": ("#E69F00", "s"),
    "kg_trace": ("#009E73", "D"),
    "sql_object": ("#D55E00", "^"),
    "sql_checked": ("#CC79A7", "v"),
    "v87": ("#555555", "P"),
}
TIER_NAMES = {
    "PROVEN": "PROVEN",
    "CONDITIONAL_CHECKED": "CONDITIONAL, đã kiểm",
    "CONDITIONAL_UNCHECKED": "CONDITIONAL, còn mở",
    "REFUTED": "REFUTED",
    "UNKNOWN": "UNKNOWN",
}


def num(x):
    return f"{x:,}".replace(",", ".")


def pct(x, digits=2):
    if x is None:
        return "—"
    return f"{100 * x:.{digits}f}%".replace(".", ",")


def _table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _methods(m, scope, names):
    rows = []
    for name in names:
        r = m["methods"][scope][name]
        rows.append(
            (
                LABELS[name],
                pct(r["coverage"]),
                pct(r["risk"]),
                f"{num(r['wrong'])}/{num(r['concluded'])}",
                pct(r["violation_precision"], 1),
                pct(r["violation_recall"], 1),
            )
        )
    return _table(
        ("Phương pháp", "Độ phủ", "Rủi ro", "Sai/kết luận", "Chính xác VP", "Thu hồi VP"),
        rows,
    )


def _tiers(m, scope):
    t = m["tiers"][scope]
    rows = []
    for key, name in TIER_NAMES.items():
        s = t.get(key, {})
        binary, wrong = s.get("binary", 0), s.get("wrong", 0)
        rows.append(
            (
                name,
                num(s.get("pairs", 0)),
                num(binary),
                num(wrong),
                pct(wrong / binary if binary else None),
            )
        )
    return _table(("Tầng", "Cặp", "Có kết luận nhị phân", "Sai", "Tỉ lệ sai"), rows)


def _families(m):
    rows = []
    for f, name in FAMILIES.items():
        if f not in m["methods"]:
            continue
        r = m["methods"][f]
        cells = [
            f"{pct(r[k]['coverage'], 1)} / {pct(r[k]['risk'])}"
            for k in ("sql_object", "sql_checked", "kg_trace", "v88", "v88_checked")
        ]
        rows.append((f"{f} · {name}", *cells))
    return _table(
        ("Họ lỗi", "SQL", "SQL + 3 kiểm", "KG trace", "v8.8", "v8.8 đã kiểm"), rows
    )


def _bootstrap(m):
    rows = []
    for scope in ("common", "extended"):
        b = m["bootstrap"][scope]
        for key, v in b.items():
            if not isinstance(v, dict):
                continue
            risk, cov = v["risk"], v["coverage"]
            rows.append(
                (
                    scope,
                    key,
                    "—" if risk is None else f"[{pct(risk[0])}; {pct(risk[1])}]",
                    "—" if cov is None else f"[{pct(cov[0])}; {pct(cov[1])}]",
                )
            )
    return _table(("Nhóm", "So sánh", "Δ rủi ro, KTC 95%", "Δ độ phủ, KTC 95%"), rows)


def _curve(m):
    rows = []
    for scope in ("clean", "common", "extended"):
        for p in m["curves"][scope]:
            j = p["max_open"]
            rows.append(
                (
                    scope,
                    "chỉ PROVEN" if j is None else f"PROVEN + CONDITIONAL ≤ {j} giả định mở",
                    pct(p["coverage"]),
                    pct(p["risk"]),
                )
            )
    return _table(("Nhóm", "Nhận vào", "Độ phủ", "Rủi ro"), rows)


def _queue(m, limit=20):
    rows = [
        (q["atom"], q["audience"], num(q["records"]), num(q["violations"]))
        for q in m["decisions"]["queue"][:limit]
    ]
    return _table(("Giả định mở", "Người trả lời", "Bản ghi phụ thuộc", "Trong đó vi phạm"), rows)


def _legal(m):
    rows = [
        (
            code,
            r["clause"],
            ", ".join(r["excluded_under"]) or "—",
            "có" if r["party"] else "—",
            r["legal_atoms"],
        )
        for code, r in m["legal"]["rules"].items()
    ]
    return _table(
        ("Luật", "Điều khoản", "Bị loại trừ dưới chế độ", "Giả định Điều 7", "Số giả định"),
        rows,
    )


def _resolved(m):
    rows = []
    for p in m["legal"]["provisions"]:
        c = m["legal"]["resolved"].get(p["atom"], {})
        rows.append(
            (p["atom"], p["reading"], c.get("true", 0), c.get("false", 0), c.get("open", 0))
        )
    return _table(("Giả định", "Nội dung", "Đúng", "Sai", "Mở"), rows)


MODES = {
    "dev": ("dev", "hồ sơ dev"),
    "rehearsal": ("diễn tập đường D4 trên dev", "hồ sơ dev"),
    "heldout": ("D4, chạy một lần", "hồ sơ D4"),
}


def _intro(a):
    mode = a.get("mode", "dev")
    cases = f"{num(a.get('cases', 125))} {MODES[mode][1]}"
    data = (
        f"Dữ liệu: {cases}, {a['scenarios']} kịch bản không dùng tài liệu ngoài, "
        f"{num(a['unique_views'])} view khác nhau ({num(a['fresh_views'])} view mở rộng tính mới). "
        "Nhãn tham chiếu là kết luận closed-world trên log sạch, một chuẩn kỹ thuật, không phải "
        "kết luận pháp lý. "
    )
    if mode == "dev":
        return (
            data
            + "Chưa mở D4. Bất biến học chéo 5 phần theo hồ sơ. Ba baseline đóng băng tái lập "
            "đúng số đã công bố: "
            + "; ".join(f"{k} {v}" for k, v in a["reproduced"].items())
            + "."
        )
    if mode == "rehearsal":
        return (
            data
            + "Đây là lần diễn tập đúng đường mã của D4 trên dev. Bất biến học trên toàn bộ dev "
            "rồi chấm lại chính dev, nên số liệu lạc quan và không dùng để báo cáo."
        )
    return (
        data
        + "D4 được mở một lần trong lượt chạy chủ sở hữu v8.4.1. Bất biến học trên toàn bộ "
        "125 hồ sơ dev, không học gì trên D4. Mã v8.8 và giả thuyết được chốt trước lượt chạy."
    )


def _preregistered(m):
    p = m.get("preregistered")
    if not p:
        return []
    mode = m["audit"].get("mode", "dev")
    note = (
        "Ngưỡng chốt sau khi xem dev, nên kết quả dev chỉ mô tả; chỉ D4 kiểm định."
        if mode != "heldout"
        else "Ngưỡng chốt trước D4 và không chỉnh theo D4."
    )
    rows = [
        (c["key"], c["claim"], c["rule"], c["observed"], "đạt" if c["passed"] else "KHÔNG đạt")
        for c in p["checks"]
    ]
    return [
        "",
        f"## 13. Giả thuyết đăng ký trước ({p['fixed']})",
        "",
        note,
        "",
        _table(("Mã", "Phát biểu", "Ngưỡng", "Kết quả", "Đánh giá"), rows),
    ]


def markdown(m):
    a, d, r = m["audit"], m["decisions"], m["recomputation"]
    mode = a.get("mode", "dev")
    cases = num(a.get("cases", 125))
    mono = m["monotonicity"]
    proven_total = sum(v["proven"] for v in mono.values())
    proven_wrong = sum(v["proven_wrong"] for v in mono.values())
    hz = m["hypotheses"]
    order = (
        "github",
        "sql_object",
        "kg_trace",
        "sql_checked",
        "v87",
        "v88_proven",
        "v88_checked",
        "v88",
    )
    ablations = ("abl_footprint", "abl_checks_only", "abl_no_proven", "v88")
    parts = [
        f"# BPIC 2017 · v8.8 · Kết luận có giả định tường minh ({MODES[mode][0]})",
        "",
        _intro(a),
        "",
        ("Cặp chấm điểm là cặp hồ sơ × luật có nhãn nhị phân (đạt hoặc vi phạm). Độ phủ là tỉ lệ cặp "
        "có kết luận nhị phân. Rủi ro là tỉ lệ sai trong các kết luận đó. VP là vi phạm."),
        "",
        "## 1. Kết quả chính",
    ]
    for scope, title in (
        ("clean", "Log sạch"),
        ("common", "Nhiễu thường gặp F1–F9"),
        ("extended", "Nhiễu mở rộng F10–F18"),
    ):
        parts += ["", f"### {title}", "", _methods(m, scope, order)]
    parts += [
        "",
        "## 2. Phân tầng kết luận",
    ]
    for scope in ("clean", "common", "extended"):
        parts += ["", f"### {scope}", "", _tiers(m, scope)]
    parts += [
        "",
        "## 3. Theo họ lỗi (độ phủ / rủi ro)",
        "",
        _families(m),
        "",
        "## 4. Loại bỏ thành phần (nhiễu thường gặp)",
        "",
        _methods(m, "common", ablations),
        "",
        ("Bác theo vết hoạt động bỏ qua kết luận cụ thể. Chỉ kiểm toàn vẹn bỏ bất biến đã học. "
        "Bỏ PROVEN dùng kết luận SQL thay cho quyết định v8.7."),
        "",
        "## 5. Khoảng tin cậy bootstrap theo hồ sơ",
        "",
        (f"{m['bootstrap']['common']['draws']} lần lấy mẫu lại {cases} hồ sơ, hạt giống "
        f"{m['bootstrap']['common']['seed']}. Δ = v8.8 trừ phương pháp so sánh."),
        "",
        _bootstrap(m),
        "",
        "## 6. Đường rủi ro theo độ phủ, không cần chỉnh ngưỡng",
        "",
        "Nhận lần lượt PROVEN, rồi các kết luận CONDITIONAL có tối đa j giả định chưa được kiểm.",
        "",
        _curve(m),
        "",
        "![Rủi ro theo độ phủ](risk_coverage.png)",
        "",
        "## 7. Tính đơn điệu khi chỉ mất thông tin",
        "",
        (f"Trên các họ chỉ xóa (F1, F3, F4, F5, F7, F15), tầng PROVEN có {num(proven_total)} kết luận, "
        f"sai {num(proven_wrong)}. Giả định `complete:offer` (không mất trọn một offer) được nêu tên "
        "vì v8.7 dựa ngầm vào nó; kết luận cần giả định này không vào tầng PROVEN."),
        "",
        "## 8. Câu hỏi cần trả lời trên log sạch",
        "",
        f"{num(d['records'])} bản ghi kết luận, {num(d['violations'])} vi phạm "
        f"(chuẩn có {num(d['gold_violations'])}). {num(d['violations_with_pattern'])} vi phạm thuộc "
        "ba mẫu giá trị lặp lại: "
        + ", ".join(f"{k.split(':')[1]} {v}" for k, v in d["pattern_violations"].items())
        + ". Mỗi mẫu là một câu hỏi cho chuyên gia nghiệp vụ, không đổi nhãn.",
        "",
        _queue(m),
        "",
        (f"H-Z1 ({hz['H-Z1']['claim']}): {hz['H-Z1']['cases']} hồ sơ, "
        f"{hz['H-Z1']['counterexamples']} phản ví dụ. H-Z2 ({hz['H-Z2']['claim']}): "
        f"{hz['H-Z2']['cases']} hồ sơ, {hz['H-Z2']['counterexamples']} phản ví dụ. "
        "Hai giả thuyết đăng ký trước để kiểm lại trên D4 (mục 13)."),
        "",
        "## 9. Giả định áp dụng pháp lý từ tham chiếu chéo",
        "",
        ("Chế độ một phần của Điều 2(3)–(6) chỉ giữ các điều được liệt kê qua cạnh REFERS_TO. "
        "Một luật mang giả định của chế độ khi điều khoản của nó nằm ngoài danh sách. Điều 7 "
        "tham chiếu Điều 5 và 6 nên chỉ luật thuộc Điều 5 mang giả định về bên có nghĩa vụ."),
        "",
        _legal(m),
        "",
        f"Giải quyết theo thuộc tính hồ sơ trên {cases} {MODES[mode][1]}:",
        "",
        _resolved(m),
        "",
        "## 10. Tính lại theo phụ thuộc",
        "",
        (f"Sổ có {num(r['records'])} bản ghi và {r['atoms']} giả định mở. Đổi một giả định chạm trung "
        f"bình {r['single_change_mean_touched']:.0f} bản ghi ({pct(r['single_change_mean_share'], 1)}), "
        f"tối đa {num(r['single_change_max_touched'])}. Chuỗi {r['sequence_steps']} lần đổi ngẫu nhiên "
        f"chạm {num(r['sequence_touched'])} bản ghi thay vì {num(r['sequence_full_cost'])} nếu tính lại "
        "toàn bộ; kết quả cập nhật tăng dần trùng tính lại toàn bộ ở mọi bước."),
        "",
        "## 11. Bất biến đã học (toàn bộ dev)",
        "",
        _table(("Loại", "Số bất biến"), sorted(m["invariants"]["full"].items())),
        "",
        "## 12. Giới hạn",
        "",
        "- Nhãn là kết luận closed-world trên log sạch, không phải sự thật pháp lý.",
        {
            "dev": "- Bất biến học trên 125 hồ sơ dev; kết quả dev dùng cross-fit 5 phần, D4 chưa chạy.",
            "rehearsal": "- Diễn tập chấm dev bằng bất biến học trên chính dev; chỉ để kiểm đường mã.",
            "heldout": "- Bất biến học trên 125 hồ sơ dev và áp nguyên cho D4; lưới nhiễu là nhiễu tổng hợp.",
        }[mode],
        ("- Mất một sự kiện trông y hệt vi phạm thật (ví dụ O_Sent bị xóa) không bác được; "
        "kết luận đó giữ giả định `complete:` mở và vào hàng câu hỏi cho chủ dữ liệu."),
        ("- Đảo CreditScore 0 thành dương trên khoản Limit raise được chấp nhận tạo giá trị hợp lệ "
        "(dev có 4/18 khoản như vậy), nên không bất biến nào bắt được."),
        "- Mất trọn một offer không có dấu vết; `complete:offer` luôn mở.",
        ("- Lớp áp dụng pháp lý dựa trên văn bản 2008/48/EC trong đồ thị; câu hỏi pháp lý cần "
        "chuyên gia độc lập trả lời."),
    ]
    parts += _preregistered(m)
    parts.append("")
    return "\n".join(parts)


def figure(m, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), constrained_layout=True)
    for ax, scope, title in (
        (axes[0], "common", "Common faults (F1–F9)"),
        (axes[1], "extended", "Extended faults (F10–F18)"),
    ):
        curve = m["curves"][scope]
        color, marker = STYLE["v88"]
        ax.plot(
            [100 * p["coverage"] for p in curve],
            [100 * (p["risk"] or 0) for p in curve],
            color=color,
            marker=marker,
            markersize=8,
            linewidth=2,
            label=LABELS["v88"] + " (≤ j open assumptions)",
            zorder=3,
        )
        ends = ((curve[0], "PROVEN only", (-4, 10)), (curve[-1], "v8.8, all tiers", (6, 8)))
        for p, text, offset in ends:
            ax.annotate(text, (100 * p["coverage"], 100 * (p["risk"] or 0)),
                        textcoords="offset points", xytext=offset, fontsize=8,
                        color="#333333")
        spots = {}
        for name in ("github", "sql_object", "kg_trace", "sql_checked", "v87"):
            r = m["methods"][scope][name]
            color, marker = STYLE[name]
            x, y = 100 * r["coverage"], 100 * (r["risk"] or 0)
            ax.scatter(
                [x],
                [y],
                color=color,
                marker=marker,
                s=80,
                edgecolors="white",
                linewidths=1.5,
                label=LABELS[name],
                zorder=4,
            )
            spots.setdefault((round(x, 2), round(y, 2)), []).append(name)
        for (x, y), names in spots.items():
            # Identical results share one label instead of overprinting.
            low = y < 1  # near the axis, next to the v8.8 curve: use a leader line
            ax.annotate(" = ".join(LABELS[n] for n in names), (x, y),
                        textcoords="offset points", xytext=(16, 34) if low else (6, 4),
                        fontsize=8, color="#333333",
                        arrowprops={"arrowstyle": "-", "color": "#888888", "lw": 0.8}
                        if low else None)
        ax.set_title(title, fontsize=11)
        ax.set_xlabel("Coverage (% of scorable pairs concluded)")
        ax.set_ylabel("Risk (% of conclusions wrong)")
        ax.set_xlim(0, 100)
        ax.set_ylim(bottom=0)
        ax.grid(color="#DDDDDD", linewidth=0.6)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=3, fontsize=8, frameon=False)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def write(m, folder):
    folder = Path(folder)
    (folder / "REPORT.md").write_text(markdown(m), encoding="utf-8", newline="\n")
    figure(m, folder / "risk_coverage.png")
