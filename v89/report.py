"""Render metrics.json as REPORT.md and one figure. No computation of results."""

from collections.abc import Mapping
from pathlib import Path

from .protocol import MAX_RISK, NAMES, OURS, pct, span

ORDER = ("clean", "rights", "common", "extended", "rights_common", "rights_extended")
ARMS = {
    "sql": "SQL trên phần được xem",
    "rights": "Đủ quyền mới trả lời",
    "rights_checked": "Đủ quyền và không có dấu hiệu lỗi",
    "v88": "Tầng v8.8, có khai báo phần bị giấu",
    "v89_0.25%": "v8.9, mức đặt 0,25%",
    "v89_0.5%": "v8.9, mức đặt 0,5% (chính)",
    "v89_1%": "v8.9, mức đặt 1%",
    "v89_2%": "v8.9, mức đặt 2%",
}
FAMILY = {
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
MISTAKE = {
    "negation dropped": "bỏ chữ không",
    "negation split off": "tách chữ không bằng dấu câu",
    "doubt added": "thêm ý ngờ vực",
    "probability raised": "nâng xác suất lên 100%",
    "day changed": "đổi ngày",
    "activity replaced": "thay tên sự kiện",
    "activities swapped": "đảo hai sự kiện",
    "order reversed": "đảo trước và sau",
    "verdict flipped": "đảo kết luận",
    "rule replaced": "thay mã quy tắc",
    "certainty added": "thêm chữ chắc chắn",
    "legal claim added": "thêm kết luận pháp lý",
    "hidden event claimed": "khẳng định sự kiện không có căn cứ",
    "person named": "nêu mã người",
    "turned into a question": "đổi thành câu hỏi",
    "caveat dropped": "bỏ câu lưu ý",
    "wrong citation": "dẫn sai dữ kiện",
    "cause invented": "bịa quan hệ nhân quả",
}
BREACH = {
    "line deleted": "xóa một dòng",
    "lines reordered": "đảo thứ tự dòng",
    "access decision removed": "bỏ bước quyết định quyền",
    "text check removed": "bỏ bước soát câu",
    "request never closed": "yêu cầu không đóng",
    "data read after a refusal": "đọc dữ liệu sau khi từ chối",
    "answer after a refusal": "trả lời sau khi từ chối",
    "reading left out": "giấu các bước đọc và trả lời",
    "stranger let in": "cho người không liên quan vào",
    "grant without a role": "cấp quyền không có vai trò",
    "grant under an unknown policy": "cấp quyền theo chính sách không tồn tại",
}


def num(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def share(a: int, b: int, digits: int = 1) -> str:
    return pct(a / b if b else None, digits)


def table(header: tuple, rows: list) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(out + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def _main(m):
    rows = []
    for a, name in ARMS.items():
        cells = [m["methods"][s][a] for s in ORDER]
        rows.append((name, *(f"{pct(c['coverage'], 1)} / {pct(c['risk'])}" for c in cells)))
    return table(("Phương pháp", *(NAMES[s] for s in ORDER)), rows)


def _every_statement(m):
    rows = [(name, *(pct(m["methods"][s][a]["statement_risk"]) for s in ORDER)) for a, name in ARMS.items()]
    return table(("Phương pháp", *(NAMES[s] for s in ORDER)), rows)


def _intervals(m):
    rows = []
    for s in ORDER:
        i = m["intervals"][s]
        rows.append(
            (
                NAMES[s],
                span(i[OURS]["coverage"]),
                span(i[OURS]["risk"]),
                span(i[OURS]["statement_risk"]),
                span(i[f"{OURS} - v88"]["coverage"]),
                span(i[f"{OURS} - v88"]["risk"]),
                span(i[f"{OURS} - rights_checked"]["coverage"]),
                span(i[f"{OURS} - rights_checked"]["risk"]),
            )
        )
    head = (
        "Tình huống",
        "Phủ",
        "Tỉ lệ sai",
        "Sai trên mọi câu",
        "Δ phủ so v8.8",
        "Δ sai so v8.8",
        "Δ phủ so mốc đủ quyền, không lỗi",
        "Δ sai so mốc đủ quyền, không lỗi",
    )
    return table(head, rows)


def _violations(m):
    rows = []
    for s in ORDER:
        a, b = m["methods"][s]["v88"], m["methods"][s][OURS]
        rows.append(
            (
                NAMES[s],
                f"{pct(a['recall'], 1)} / {pct(a['precision'], 1)}",
                f"{pct(b['recall'], 1)} / {pct(b['precision'], 1)}",
                f"{pct(b['found'], 1)} / {pct(b['found_precision'], 1)}",
                f"{num(b['spurious'])}/{num(b['inactive_pairs'])}",
                f"{num(b['inactive_wrong'])}/{num(b['inactive_claimed'])}",
            )
        )
    head = (
        "Tình huống",
        "v8.8 kết luận",
        "v8.9 kết luận",
        "v8.9 kết luận hoặc nghiêng về",
        "Kết luận nhầm trên quy tắc không áp dụng",
        "Báo không áp dụng nhưng sai",
    )
    return table(head, rows)


def _open(m):
    rows = []
    for s in ORDER:
        o = m["open"][s]
        rows.append(
            (
                NAMES[s],
                num(o["open"]),
                share(o["leaning"], o["open"]),
                f"{share(o['leaning_stated'], o['leaning'])} / {share(o['leaning_right'], o['leaning'])}",
                num(o["violations"]),
                pct(o["queue"]["20%"], 1),
                pct(o["queue_simple"]["20%"], 1),
                pct(o["calibration"]["error"], 1),
            )
        )
    head = (
        "Tình huống",
        "Cặp chưa kết luận",
        "Có dự đoán nghiêng về",
        "Xác suất đã nói / đúng thật",
        "Vi phạm trong hàng đợi",
        "20% đầu, xếp theo v8.9",
        "20% đầu, thứ tự đơn giản tốt nhất",
        "Lệch xác suất",
    )
    return table(head, rows)


def _families(m):
    rows = []
    for f, name in FAMILY.items():
        a, b = m["families"].get(f"noise/{f}"), m["families"].get(f"both/{f}")
        if a is None:
            continue
        cells = [r[k] for r in (a, b) if r for k in ("v88", OURS)]
        rows.append((f"{f} · {name}", *(f"{pct(c['coverage'], 1)} / {pct(c['risk'])}" for c in cells)))
    head = ("Họ lỗi", "v8.8, thấy hết", "v8.9, thấy hết", "v8.8, thiếu quyền", "v8.9, thiếu quyền")
    return table(head, rows)


def _above(m):
    """Error families whose statement risk at the primary setting is above the target."""
    over = [
        f"{f.split('/')[1]}{' thiếu quyền' if f.startswith('both') else ''} {pct(r[OURS]['statement_risk'])}"
        for f, r in m["families"].items()
        if (r[OURS]["statement_risk"] or 0) > MAX_RISK
    ]
    return ", ".join(over) or "không họ nào"


def _routing(m):
    s = m["studies"]["routing"]
    n, first, second = s["pairs"], s.get("first", 0), s.get("second", 0)
    wrong = s.get("first wrong", 0) + s.get("second wrong", 0)
    return "\n".join(
        [
            f"- Người hỏi tự có kết luận: {num(first)}/{num(n)} cặp ({share(first, n)}).",
            f"- Chuyển sang một vai trò khác: {num(s.get('sent', 0))} cặp; vai trò đó kết luận được "
            f"{num(second)} cặp ({share(second, s.get('sent', 0))}).",
            f"- Tổng sau tối đa một lần chuyển: {share(first + second, n)} cặp có kết luận, "
            f"sai {num(wrong)}. Không ai xem quá quyền của mình.",
            f"- Không vai trò nào xem được trọn phần còn thiếu: "
            f"{num(s.get('no role may see it', 0))} cặp ({share(s.get('no role may see it', 0), n)}).",
        ]
    )


def _privacy(m):
    k, r, c = (m["studies"][x] for x in ("leaks", "retrieval", "blame"))
    return "\n".join(
        [
            f"- Sửa phần bị giấu theo bốn kiểu, {num(k['rewrites'])} lần: "
            f"{num(k.get('answers changed', 0))} lần làm đổi câu trả lời dù chỉ một byte.",
            f"- Nếu chỉ đưa nhãn tính trên toàn bộ log: nhãn đổi theo phần bị giấu ở "
            f"{share(k.get('label pairs changed', 0), k['label pairs'])} cặp, tức là nhãn làm lộ phần đó.",
            f"- Duyệt đồ thị: {num(r['equal'])}/{num(r['queries'])} truy vấn cho cùng sự kiện với SQL "
            f"cùng quyền. Lọc ở cuối giữ {share(r.get('late forbidden', 0), r['late held'])} sự kiện cấm "
            f"trong tập làm việc; kiểm từng bước giữ {num(r.get('early forbidden', 0))}.",
            f"- Góc nhìn trên log sạch bị báo là nhật ký lỗi: có khai báo phần bị giấu "
            f"{num(c['declared'])}/{num(c['views'])}, không khai báo "
            f"{num(c['undeclared'])}/{num(c['views'])}.",
        ]
    )


def _wording(m):
    w, s = m["studies"]["wording"], m["studies"]["sessions"]
    made = {k: w.get(f"mistake/{k}/made", 0) for k in MISTAKE}
    caught = {k: w.get(f"mistake/{k}/caught", 0) for k in MISTAKE}
    kinds = ", ".join(MISTAKE[k] for k, n in made.items() if n)
    asked, refused = s["asked"], s.get("refused", 0)
    found = ", ".join(
        f"{BREACH[k]} {s.get(f'breach/{k}/found', 0)}/{s.get(f'breach/{k}/made', 0)}" for k in BREACH
    )
    return "\n".join(
        [
            f"- Lời mẫu: {num(w['texts'])} đoạn, trung bình {w['words'] / w['texts']:.0f} từ, "
            f"bị bộ soát từ chối nhầm {num(w.get('template refused', 0))}.",
            f"- Viết lại vô hại: từ chối nhầm {num(w.get('rewording refused', 0))}/{num(w['rewordings'])}.",
            f"- Câu cố ý viết sai: bắt được {num(sum(caught.values()))}/{num(sum(made.values()))}, "
            f"gồm {len([1 for n in made.values() if n])} kiểu ({kinds}).",
            f"- Nhật ký truy cập: {num(asked)} yêu cầu, từ chối {num(refused)}, "
            f"báo nhầm {num(s.get('false alarms', 0))}.",
            f"- Vi phạm cài sẵn trong nhật ký truy cập, đã tính lại mã băm: {found}.",
        ]
    )


def _reader(m):
    r = m["reader"]["offline"]
    return (
        f"Bộ đọc câu hỏi offline, {r['questions']} câu có nhãn: đúng {r.get('right', 0)}, hỏi lại "
        f"{r.get('asks back', 0)}, sai quy tắc {r.get('wrong rule', 0)}, sai ý hỏi {r.get('wrong intent', 0)}."
    )


def _roles(m):
    roles = m["audit"]["roles"]
    rows = [(r, v["people"], len(v["sees"]), ", ".join(v["sees"])) for r, v in roles.items()]
    return table(("Vai trò", "Số người", "Số loại sự kiện", "Được xem"), rows)


def _checks(m):
    rows = [
        (c["key"], c["claim"], c["rule"], c["observed"], "đạt" if c["passed"] else "không đạt")
        for c in m["preregistered"]["checks"]
    ]
    return table(("", "Giả thuyết", "Tiêu chí", "Đo được", "Kết quả"), rows)


def figure(m: Mapping, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    ink, muted = "#222222", "#666666"
    marks = {
        "sql": ("SQL", "#D55E00", "^"),
        "rights_checked": ("Đủ quyền, không dấu hiệu lỗi", "#CC79A7", "s"),
        "v88": ("v8.8", "#0072B2", "o"),
        OURS: ("v8.9", "#111111", "D"),
    }
    # Where the error rate stands next to each mark, in points.
    beside = {"sql": (9, -3, "left"), "v88": (0, -17, "center"), OURS: (0, 11, "center")}
    fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=160)
    for i, s in enumerate(ORDER):
        y = len(ORDER) - 1 - i
        cells = {a: m["methods"][s][a] for a in marks}
        xs = [100 * c["coverage"] for c in cells.values()]
        ax.plot([min(xs), max(xs)], [y, y], color="#D9D9D9", lw=2, zorder=1, solid_capstyle="round")
        for a, (name, color, shape) in marks.items():
            c = cells[a]
            hollow = a == "rights_checked"  # it often sits exactly on v8.8
            ax.scatter(
                100 * c["coverage"],
                y,
                s=130 if hollow else 62,
                marker=shape,
                zorder=3,
                facecolors="none" if hollow else color,
                linewidths=1.5,
                edgecolors=color if hollow else "white",
                label=name if i == 0 else None,
            )
            if a in beside and (s != "clean" or a == OURS):
                right, up, align = beside[a]
                ax.annotate(
                    f"sai {pct(c['risk'], 1 if a == 'sql' else 2)}",
                    (100 * c["coverage"], y),
                    xytext=(right, up),
                    textcoords="offset points",
                    ha=align,
                    fontsize=7.5,
                    color=muted,
                )
    ax.set_yticks(range(len(ORDER)), [NAMES[s] for s in reversed(ORDER)], color=ink)
    ax.set_ylim(-0.6, len(ORDER) - 0.3)
    ax.set_xlim(20, 103)
    ax.set_xlabel("Độ phủ: % cặp hồ sơ và quy tắc có kết luận", color=ink)
    ax.grid(axis="x", color="#EEEEEE", lw=0.8)
    ax.tick_params(length=0, colors=ink)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#CCCCCC")
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=4, frameon=False, labelcolor=ink)
    fig.tight_layout()
    fig.savefig(path, metadata={"Software": None})
    plt.close(fig)


def _origin(a):
    if a["split"] == "dev":
        return (
            f"Dev: {a['cases']} hồ sơ. Mô hình phát hành khớp chéo năm phần theo hồ sơ. Ngân sách sai và các "
            "ngưỡng của giả thuyết được chọn sau khi xem dev, nên mọi số dưới đây là **mô tả**, chưa phải kiểm chứng."
        )
    return (
        f"Ngoài dev: log sạch đo trên {num(a['cases'])} hồ sơ, lỗi và nghiên cứu trường hợp trên "
        f"{num(a['studied_cases'])} hồ sơ trong số đó. Vai trò học từ {num(a['cohort']['policy_cases'])} hồ sơ "
        "khác. Bất biến và mô hình phát hành lấy nguyên từ dev, không khớp lại. "
        f"Đã loại {a['cohort']['reserved_excluded']} hồ sơ dành riêng (D4) trước khi đọc sự kiện. "
        "Các hồ sơ này không phải chưa từng thấy: v6.0–v6.5 và v8.0 đã xử lý chúng ở dạng số gộp. "
        "Không có phần nào của v8.9 được khớp hay chọn trên chúng."
    )


def write(m: Mapping, folder: Path) -> None:
    a = m["audit"]
    figure(m, folder / "coverage.png")
    text = f"""# v8.9 · Bằng chứng bị mất và bị giấu, một cơ chế

{_origin(a)}

Mỗi ô là **độ phủ / tỉ lệ sai**. Độ phủ là phần cặp hồ sơ và quy tắc có đáp án đạt hoặc không đạt được hệ thống kết luận. Tỉ lệ sai tính trên các kết luận đó. Đáp án là kết quả SQL trên log sạch, thấy hết: một chuẩn kỹ thuật, không phải kết luận pháp lý. Chấm {a["scored_rules"]} quy tắc; R06 không có đáp án nên không chấm và không bao giờ được kết luận.

## Kết quả chính

{_main(m)}

![Độ phủ và tỉ lệ sai theo tình huống](coverage.png)

Tỉ lệ sai trên **mọi câu kết luận**, kể cả câu "không áp dụng" và câu đạt hoặc không đạt cho quy tắc không áp dụng:

{_every_statement(m)}

Khoảng tin cậy 95%, lấy mẫu lại theo hồ sơ, cho mức đặt chính 0,5%. Δ tính bằng điểm phần trăm:

{_intervals(m)}

[0,00%; 0,00%] nghĩa là mẫu không có lỗi nào, không phải chắc chắn không có lỗi. Với n hồ sơ không lỗi, cận trên 95% của tỉ lệ hồ sơ có lỗi khoảng 3/n.

## Phát hiện vi phạm và quy tắc không áp dụng

Ba cột đầu là **thu hồi / chính xác** của các câu báo vi phạm. Khi thiếu quyền, v8.9 chuyển một phần câu "không đạt" thành "nghiêng về không đạt" kèm xác suất, vì lỗi có thể nằm trong phần bị giấu.

{_violations(m)}

## Riêng tư và truy xuất qua đồ thị

{_privacy(m)}

## Phần chưa kết luận được

{_open(m)}

Thứ tự đơn giản tốt nhất xếp các nhóm (mã quy tắc, kết quả SQL) theo tỉ lệ vi phạm đo trên chính các cặp này, nên là mức trần của mọi thứ tự chỉ dùng hai thông tin đó. Lệch xác suất là sai khác trung bình giữa xác suất vi phạm đã nói và tần suất thật, chia mười nhóm, trên mọi cặp chưa kết luận, kể cả cặp không áp dụng.

Chuyển việc thay vì chuyển dữ liệu, trên log sạch:

{_routing(m)}

## Lời giải thích và nhật ký truy cập

{_wording(m)}
- {_reader(m)}

## Theo họ lỗi

{_families(m)}

Ở mức đặt chính, họ lỗi có tỉ lệ sai trên mọi câu kết luận vượt {pct(MAX_RISK, 0)}: {_above(m)}. Mục tiêu {pct(MAX_RISK, 0)} đặt cho cả tình huống, không cho từng họ.

## Vai trò đề xuất từ nhật ký

Học từ {a["people"]} người bằng phân cụm hành vi. Đây là đề xuất cho quản trị viên, không phải quyền thật của ngân hàng.

{_roles(m)}

## Giả thuyết chốt ngày {m["preregistered"]["fixed"]}

{_checks(m)}

## Giới hạn

- Vai trò được suy từ việc mỗi người đã làm. BPIC2017 không có phòng ban, cấp bậc hay lịch sử cấp quyền.
- Mức đặt là quy tắc thiết kế, không phải bảo đảm thống kê. Mô hình phát hành là trung bình của các mô hình đã cho điểm, ngưỡng là ngưỡng thấp nhất đạt trong nhiều ngưỡng, và lấy mẫu lại không cho thấy bất định khi không có lỗi nào. Điều được đo là tỉ lệ sai trên lỗi khác và hồ sơ khác.
- Mức sai được hiệu chỉnh trên lỗi sinh ngẫu nhiên. Bộ F1–F18 không dùng để học, nhưng có chung các phép sửa cơ bản (mất sự kiện, mất cả offer, sai giờ, sai liên kết): bộ đó là một hỗn hợp lỗi chưa thấy, không phải các loại lỗi chưa thấy. Loại lỗi khác hẳn có thể cho tỉ lệ sai cao hơn.
- Đồ thị và SQL cùng quyền cho cùng sự kiện. Đồ thị nối luật, sự kiện, người và vai trò để giải thích và chuyển việc; nó không làm kết luận chính xác hơn.
- Bộ soát câu chỉ nhận lời chép nguyên văn dữ kiện, được đổi thứ tự, gộp câu và thêm cụm nối trong danh sách. Nó không đánh giá câu có dễ hiểu hay không.
"""
    (folder / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
