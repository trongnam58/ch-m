"""The Vietnamese report, built from metrics.json only."""

from collections.abc import Mapping

from v90.base.protocol import NAMES, pct, span

from . import protocol, questions
from .layer import DEPENDS, HOLDS, LOG_ONLY, UNSEEN

TITLES = {
    HOLDS: "không cách hiểu nào ra vi phạm",
    DEPENDS: "tùy cách hiểu",
    UNSEEN: "không đủ quyền để biết",
    LOG_ONLY: "vi phạm ở mọi cách hiểu, trên log này",
}
WHERE = {
    "dev": "125 hồ sơ dev, mỗi hồ sơ được chấm bằng mô hình v9.0 không học từ nó. Lớp này được thiết kế trên dev, "
    "nên số dev chỉ là mô tả.",
    "external": "Cùng hồ sơ External của v9.0: 1.000 hồ sơ log sạch, 300 hồ sơ có lỗi cài thêm. Kết quả của v9.0 "
    "trên các hồ sơ này đã biết trước; số của lớp này thì chưa.",
}


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows)]


def _shares(m: Mapping) -> list[str]:
    rows = []
    for scope, r in m["scopes"].items():
        cells = [pct(r["rates"][s], 1) for s in TITLES]
        rows.append([NAMES[scope], f"{r['counts']['notes']:,}".replace(",", "."), *cells])
    return _table(["Tình huống", "Số kết luận", *TITLES.values()], rows)


def _wrong(m: Mapping) -> list[str]:
    rows = []
    for scope, r in m["scopes"].items():
        cells = []
        for s in (HOLDS, DEPENDS, LOG_ONLY):
            n, bad, added = (r["counts"].get(k) for k in (s, f"{s} wrong", f"{s} added"))
            own = "" if added is None else f"; do lớp này: {added}"
            cells.append(
                f"{pct(r['rates'][f'{s} wrong'])} ({bad}/{n}{own}) {span(r['intervals'].get(f'{s} wrong'))}"
                if n
                else "—"
            )
        rows.append([NAMES[scope], *cells])
    return _table(["Tình huống", *(f"Sai: {TITLES[s]}" for s in (HOLDS, DEPENDS, LOG_ONLY))], rows)


def _order(m: Mapping) -> list[str]:
    o, book = m["order"], questions.load()
    rows = [["Chưa hỏi gì", "", f"{o['settled']}/{o['pairs']}", pct(o["settled"] / o["pairs"], 1)]]
    rows += [[f"+ {q}", book[q].ask, f"{n}/{o['pairs']}", pct(n / o["pairs"], 1)] for q, n in o["asked"]]
    return _table(["Đã có câu trả lời", "Câu hỏi", "Cặp hồ sơ và quy tắc đã rõ", "Tỉ lệ"], rows)


def markdown(m: Mapping) -> str:
    o, split = m["order"], m["audit"]["split"]
    lines = [
        "# Lớp cách hiểu luật, đặt cạnh kết luận của v9.0",
        "",
        WHERE[split],
        "",
        "Lớp này chỉ đọc kết luận của v9.0, không sửa. Đã đối chiếu: số cặp, số kết luận và số sai của v9.0 "
        "trên tám quy tắc trùng với kết quả đã công bố ở mọi tình huống.",
        "",
        "Mỗi kết luận nhận một nhãn. Nhãn được chấm bằng chính các cách hiểu đó trên log sạch, thấy hết. "
        "Sáu chỗ để ngỏ do nhóm viết, chưa có chuyên gia xác nhận là đủ hay đúng.",
        "",
        "## Kết luận chia theo nhãn",
        "",
        *_shares(m),
        "",
        "## Nhãn sai bao nhiêu",
        "",
        'Chỉ tính câu đạt và không đạt, không tính câu "không áp dụng". Trong ngoặc vuông là khoảng tin cậy 95%, lấy mẫu lại theo hồ sơ. '
        '"Do lớp này" là nhãn sai dù kết luận của v9.0 đúng; phần còn lại là lỗi thừa hưởng từ v9.0.',
        "",
        *_wrong(m),
        "",
        'Cột cuối giải thích vì sao hệ thống không nói "vi phạm ở mọi cách hiểu" như một kết luận: '
        "bản ghi bị mất trông giống hệt việc không làm.",
        "",
        "## Nên hỏi câu nào trước",
        "",
        "Trên log sạch, thấy hết. Một cặp đã rõ khi các cách hiểu còn lại cho cùng kết quả, dù câu trả lời là gì. "
        "Dòng cuối luôn là 100%.",
        "",
        *_order(m),
        "",
        f"Trong {o['violations']} vi phạm theo cách hiểu hiện tại, {o['violations under every reading']} "
        "vẫn là vi phạm ở mọi cách hiểu.",
        "",
        f"## Giả thuyết chốt ngày {protocol.FIXED}",
        "",
        *_table(
            ["", "Giả thuyết", "Tiêu chí", "Đo được", "Kết quả"],
            [
                [h["key"], h["text"], h["rule"], h["got"], "đạt" if h["ok"] else "**không đạt**"]
                for h in m["checks"]
            ],
        ),
        "",
    ]
    return "\n".join(lines)
