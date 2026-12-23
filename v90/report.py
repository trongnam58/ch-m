"""Render metrics.json as REPORT.md and one figure. No computation of results."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from .base.report import FAMILY, num, share, table
from .protocol import BIT, LOST, NAMES, OLD, OURS, PLANTED, RIGHTS, pct, span

ORDER = tuple(NAMES)
ARMS = {
    "sql": "SQL trên phần được xem",
    OLD: "v8.9",
    "v90_0.25%": "v9.0, mức đặt 0,25%",
    OURS: "v9.0, mức đặt 0,5% (chính)",
    "v90_1%": "v9.0, mức đặt 1%",
    "v90_2%": "v9.0, mức đặt 2%",
    BIT: "v9.0 và câu trả lời của bộ kiểm",
}


def _both(r: Mapping) -> str:
    return f"{pct(r['coverage'], 1)} / {pct(r['risk'])}"


def _main(m, group):
    rows = [(name, *(_both(m["methods"][group][s][a]) for s in ORDER)) for a, name in ARMS.items()]
    return table(("Phương pháp", *(NAMES[s] for s in ORDER)), rows)


def _every_statement(m):
    arms = ("sql", OLD, OURS, BIT)
    rows = [(ARMS[a], *(pct(m["methods"]["all"][s][a]["statement_risk"]) for s in ORDER)) for a in arms]
    return table(("Phương pháp, 21 quy tắc", *(NAMES[s] for s in ORDER)), rows)


def _intervals(m):
    rows = []
    for s in ORDER:
        broken, every = m["intervals"]["broken"][s], m["intervals"]["all"][s]
        delta = f"{OURS} - {OLD}"
        cells = [broken[OURS]["coverage"], broken[OURS]["risk"], broken[delta]["coverage"]]
        cells += [broken[delta]["risk"], every[OURS]["statement_risk"], every[delta]["coverage"]]
        rows.append((NAMES[s], *map(span, cells)))
    head = ("Phủ, nhóm có vi phạm", "Sai, nhóm này", "Δ phủ so v8.9, nhóm này", "Δ sai so v8.9, nhóm này")
    return table(("Tình huống", *head, "Sai mọi câu, 21 quy tắc", "Δ phủ so v8.9, 21 quy tắc"), rows)


def _lost(m):
    rows = []
    for s, name in LOST.items():
        old, new = (m["methods"]["broken"][s][a] for a in (OLD, OURS))
        both = [pct(m["methods"]["all"][s][a]["statement_risk"]) for a in (OLD, OURS)]
        rows.append((name, _both(old), _both(new), *both))
    head = ("Kiểu mất", "v8.9", "v9.0", "v8.9, sai mọi câu, 21 quy tắc", "v9.0, sai mọi câu, 21 quy tắc")
    return table(head, rows)


def _planted(m, group):
    rows = []
    for s, name in PLANTED.items():
        r = m["methods"][group][s]
        cells = [num(r[OURS]["violations"])]
        for a in (OLD, OURS, *((BIT,) if "role" in s else ())):
            wrong = r[a]["missed"] + r[a]["soothed"]
            cells.append(f"{pct(r[a]['found'], 0)} / {share(wrong, r[a]['violations'], 0)}")
        rows.append((name, *cells, *(() if "role" in s else ("—",))))
    return table(("Góc nhìn, loại vi phạm", "Số vi phạm", "v8.9", "v9.0", "v9.0 và bộ kiểm"), rows)


def _leaning(m):
    rows = []
    for s in ORDER:
        old, new = (m["methods"]["all"][s][a] for a in (OLD, OURS))
        q, p = m["queue"][s]["v89"], m["queue"][s]["v90"]
        rows.append(
            (
                NAMES[s],
                f"{num(old['leaning'])} / {pct(old['leaning_accuracy'], 1)}",
                f"{num(new['leaning'])} / {pct(new['leaning_accuracy'], 1)}",
                f"{pct(old['found'], 1)} / {pct(old['found_precision'], 1)}",
                f"{pct(new['found'], 1)} / {pct(new['found_precision'], 1)}",
                f"{pct(q['first']['20%'], 1)} → {pct(p['first']['20%'], 1)}",
                f"{pct(q['calibration'], 1)} → {pct(p['calibration'], 1)}",
            )
        )
    head = (
        "Tình huống",
        "v8.9 nghiêng về: số câu / đúng",
        "v9.0 nghiêng về: số câu / đúng",
        "v8.9 nêu vi phạm: thu hồi / chính xác",
        "v9.0 nêu vi phạm: thu hồi / chính xác",
        "Vi phạm trong 20% đầu hàng đợi",
        "Lệch xác suất",
    )
    return table(head, rows)


def _leak(m):
    rows, gains = [], []
    for log, name in (("clean", "log sạch"), ("damaged", "log hỏng")):
        k = m["leak"][log]
        for mode, words in (("three messages", "ba câu"), ("quiet", "hai câu, đã gộp")):
            mean, low, high = k[mode]["bits"]
            best = max(k[mode]["attack"].items(), key=lambda x: x[1]["gain"][0], default=None)
            told = "—"
            if best:
                a, r = best
                after = pct(r["before"] + r["gain"][0], 1)
                told = f"{a}: {pct(r['before'], 1)} → {after}, thêm {span(r['gain'][1:])}"
            bits = f"{mean:.2f} [{low:.2f}; {high:.2f}]".replace(".", ",")
            rows.append((name, words, num(k["views"]), bits, told))
        said = k["messages"]
        n = sum(said.values())
        gains.append(f"{name}: không có câu trả lời {share(said.get('no answer', 0), n)} số câu")
    head = ("Nhật ký", "Cách trả lời", "Góc nhìn", "Bit mỗi góc nhìn", "Loại sự kiện kẻ đoán được lợi nhất")
    return table(head, rows) + "\n\nTỉ lệ im lặng của bộ kiểm, " + "; ".join(gains) + "."


def _families(m):
    rows = []
    for f, name in FAMILY.items():
        a, b = m["families"].get(f"noise/{f}"), m["families"].get(f"both/{f}")
        if a:
            rows.append((f"{f} · {name}", *(_both(r[k]) if r else "—" for r in (a, b) for k in (OLD, OURS))))
    head = (
        "Họ lỗi, 21 quy tắc",
        "v8.9, thấy hết",
        "v9.0, thấy hết",
        "v8.9, thiếu quyền",
        "v9.0, thiếu quyền",
    )
    return table(head, rows)


def _studies(m):
    k, r, c = (m["studies"][x] for x in ("leaks", "retrieval", "blame"))
    w, s, g = (m["studies"][x] for x in ("wording", "sessions", "routing"))
    made = sum(v for n, v in w.items() if n.startswith("mistake/") and n.endswith("/made"))
    caught = sum(v for n, v in w.items() if n.startswith("mistake/") and n.endswith("/caught"))
    done = g.get("first", 0) + g.get("second", 0)
    return "\n".join(
        [
            f"- Sửa phần bị giấu {num(k['rewrites'])} lần: {num(k.get('answers changed', 0))} lần làm đổi "
            "câu trả lời riêng của người hỏi, dù chỉ một byte.",
            f"- Duyệt đồ thị cho cùng sự kiện với SQL cùng quyền ở {num(r['equal'])}/{num(r['queries'])} "
            f"truy vấn; số sự kiện cấm giữ trong tập làm việc: {num(r.get('early forbidden', 0))}.",
            f"- Góc nhìn trên log sạch bị báo là nhật ký lỗi: {num(c['declared'])}/{num(c['views'])}.",
            f"- Chuyển việc cho tối đa một vai trò khác, không ai xem quá quyền: {share(done, g['pairs'])} "
            f"cặp có kết luận, sai {num(g.get('first wrong', 0) + g.get('second wrong', 0))}.",
            f"- Bộ soát câu từ chối nhầm {num(w.get('template refused', 0))}/{num(w['texts'])} lời mẫu, "
            f"bắt {num(caught)}/{num(made)} câu cố ý viết sai.",
            f"- Nhật ký truy cập: {num(s['asked'])} yêu cầu, báo nhầm {num(s.get('false alarms', 0))}.",
        ]
    )


def _checks(m):
    rows = [
        (c["key"], c["claim"], c["rule"], c["observed"], "đạt" if c["passed"] else "**không đạt**")
        for c in m["preregistered"]["checks"]
    ]
    return table(("", "Giả thuyết", "Tiêu chí", "Đo được", "Kết quả"), rows)


def _origin(a):
    if a["split"] == "dev":
        return (
            f"Dev: {a['cases']} hồ sơ, khớp chéo năm phần theo hồ sơ. Thiết kế, ngân sách sai và ngưỡng của "
            "giả thuyết được chọn sau khi xem dev, nên mọi số dưới đây là **mô tả**, chưa phải kiểm chứng."
        )
    return (
        f"Ngoài dev: log sạch đo trên {num(a['cases'])} hồ sơ; lỗi, vi phạm cài thêm và nghiên cứu trường "
        f"hợp trên {num(a['studied_cases'])} hồ sơ trong số đó. Vai trò học từ "
        f"{num(a['cohort']['policy_cases'])} hồ sơ khác. "
        "Bất biến, phụ thuộc và mô hình phát hành lấy nguyên từ dev. "
        f"Đã loại {a['cohort']['reserved_excluded']} hồ sơ dành riêng (D4) trước khi đọc sự kiện. "
        "Các hồ sơ này không phải chưa từng thấy: v6.0–v6.5 và v8.0 đã xử lý chúng ở dạng số gộp."
    )


def _range(ax, m, scopes: Sequence[str]) -> None:
    marks = {
        "sql": ("SQL", "#D55E00", "^"),
        OLD: ("v8.9", "#0072B2", "o"),
        OURS: ("v9.0", "#111111", "D"),
        BIT: ("v9.0 và bộ kiểm", "#009E73", "s"),
    }
    for i, s in enumerate(scopes):
        y = len(scopes) - 1 - i
        cells = {a: m["methods"]["broken"][s][a] for a in marks if a != BIT or s in RIGHTS}
        xs = [100 * c["coverage"] for c in cells.values()]
        ax.plot([min(xs), max(xs)], [y, y], color="#D9D9D9", lw=2, zorder=1, solid_capstyle="round")
        for a, c in cells.items():
            name, color, shape = marks[a]
            x = 100 * c["coverage"]
            # The legend takes its entries from a row that shows every arm.
            label = name if s == RIGHTS[0] else None
            ax.scatter(x, y, s=62, marker=shape, zorder=3, color=color, edgecolors="white", label=label)
            if s != "clean" or a == OURS:
                up = {OLD: -16, "sql": -16, OURS: 10, BIT: 10}[a]
                text = f"sai {pct(c['risk'], 1)}"
                place = {"xytext": (0, up), "textcoords": "offset points", "ha": "center"}
                ax.annotate(text, (x, y), fontsize=7.5, color="#666666", **place)


def figure(m: Mapping, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    ink = "#222222"
    fig, ax = plt.subplots(figsize=(8.6, 4.6), dpi=160)
    _range(ax, m, ORDER)
    ax.set_yticks(range(len(ORDER)), [NAMES[s] for s in reversed(ORDER)], color=ink)
    ax.set_ylim(-0.6, len(ORDER) - 0.3)
    ax.set_xlim(20, 104)
    ax.set_xlabel("Độ phủ trên các quy tắc có vi phạm thật, % cặp hồ sơ và quy tắc", color=ink)
    ax.grid(axis="x", color="#EEEEEE", lw=0.8)
    ax.tick_params(length=0, colors=ink)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#CCCCCC")
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=4, frameon=False, labelcolor=ink)
    fig.tight_layout()
    fig.savefig(path, metadata={"Software": None})
    plt.close(fig)


def write(m: Mapping, folder: Path) -> None:
    a = m["audit"]
    figure(m, folder / "coverage.png")
    broken = a["broken_rules"]
    text = f"""# v9.0 · Phục hồi sự kiện mất, báo vi phạm không kèm bằng chứng, bớt trấn an sai

{_origin(a)}

Mỗi ô là **độ phủ / tỉ lệ sai**. Độ phủ là phần cặp hồ sơ và quy tắc có đáp án đạt hoặc không đạt được hệ thống kết luận. Tỉ lệ sai tính trên các kết luận đó. Đáp án là kết quả SQL trên log sạch, thấy hết: một chuẩn kỹ thuật, không phải kết luận pháp lý. v8.9 và v9.0 được chấm trên cùng góc nhìn, cùng vai trò.

## Quy tắc có vi phạm thật trong dev: {", ".join(broken)}

Đây là bảng chính. {a["scored_rules"] - len(broken)} quy tắc còn lại không có vi phạm nào trong dev, nên luôn nói "đạt" cũng đúng 100% ở đó.

{_main(m, "broken")}

![Độ phủ và tỉ lệ sai](coverage.png)

## Cả {a["scored_rules"]} quy tắc

{_main(m, "all")}

v9.0 không kết luận "đạt" hay "không áp dụng" cho quy tắc chưa từng có vi phạm khi bằng chứng bị giấu. Vì vậy độ phủ của cả {a["scored_rules"]} quy tắc khi thiếu quyền **thấp hơn** v8.9. Đó là chủ ý.

Tỉ lệ sai trên **mọi câu kết luận**, kể cả câu "không áp dụng":

{_every_statement(m)}

Khoảng tin cậy 95%, lấy mẫu lại theo hồ sơ. Δ tính bằng điểm phần trăm trên cùng hồ sơ:

{_intervals(m)}

[0,00%; 0,00%] nghĩa là mẫu không có lỗi nào, không phải chắc chắn không có lỗi.

## Sự kiện mất cùng lúc

Phục hồi dựa vào sự kiện ghi cùng thời khắc, nên mất cả thời khắc là chỗ yếu. Mô hình có học ba kiểu đầu; phần cuối, một loại và một nguồn thì chưa. Bốn cột phủ / sai tính trên nhóm có vi phạm thật.

{_lost(m)}

## Vi phạm cài thêm

Quy trình thật sự làm sai và log ghi đúng điều đã xảy ra. Mỗi ô: phần vi phạm được **nêu ra** (kết luận hoặc nghiêng về không đạt) / phần bị **trấn an** (đạt, nghiêng về đạt, không áp dụng). "Chỉ thiếu sự kiện" trông giống hệt một bản ghi bị mất.

Cả {a["scored_rules"]} quy tắc:

{_planted(m, "all")}

Nhóm có vi phạm thật:

{_planted(m, "broken")}

Mô hình có học từ các kiểu cài này ở hồ sơ khác, nên bảng cho biết cơ chế có hoạt động, không cho biết tần suất phát hiện vi phạm ngoài đời.

## Phần chưa kết luận: nghiêng về và hàng đợi

{_leaning(m)}

Bộ lỗi F10 và F11 đổi giá trị thành 0. Khi đó nhật ký ghi một vi phạm mà log gốc không có. v9.0 nói "nghiêng về không đạt" thay vì trấn an, nên bị tính sai ở đây. Chỉ nhìn nhật ký thì không phân biệt được lỗi ghi với vi phạm thật.

## Câu trả lời của bộ kiểm làm lộ bao nhiêu

Đo bằng một kẻ đoán biết chính sách, thấy góc nhìn của một vai trò và đã học từ hồ sơ khác, được nghe về {len(broken)} quy tắc có vi phạm thật. Đây là một mô hình đoán đơn giản: kẻ đoán giỏi hơn có thể biết thêm nhiều hơn. Số liệu mô tả, không phải cận trên.

{_leak(m)}

## Nghiên cứu trường hợp

{_studies(m)}

## Theo họ lỗi

{_families(m)}

## Giả thuyết chốt ngày {m["preregistered"]["fixed"]}

{_checks(m)}

## Giới hạn

- Phụ thuộc giữa các sự kiện học từ log dev. Quy trình khác hoặc hệ thống ghi khác phải học lại.
- Vi phạm làm thiếu một sự kiện và lỗi làm mất đúng sự kiện đó trông giống nhau. v9.0 thường chỉ nói chưa kết luận được.
- Mức đặt 0,5% là quy tắc thiết kế, không phải bảo đảm. Ngưỡng phát hành phụ thuộc mẫu bootstrap: đổi thứ tự rút mẫu làm tỉ lệ sai của v8.9 ở F1–F9 dao động từ 0,48% đến 0,53%.
- Bộ kiểm chỉ trả lời cho vai trò và quy tắc mà quản trị viên phê duyệt. Mặc định không ai được nghe. Độ phủ của dòng "và bộ kiểm" giả định mọi vai trò được nghe mọi quy tắc và ba câu không gộp. Câu "không vi phạm" nghĩa là đạt hoặc không áp dụng, dễ đúng hơn việc nêu đích danh "đạt" như các dòng khác phải làm, nên đừng so ngang độ phủ của dòng này.
- Một câu "không đạt" có thể dựa trên cách hiểu quy tắc chưa được chuyên gia xác nhận; hệ thống nêu cách hiểu đó kèm câu trả lời.
- Vai trò được suy từ hành vi trong log. BPIC2017 không có phòng ban, cấp bậc hay lịch sử cấp quyền.
"""
    (folder / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
