"""The trial as a page to read."""

from collections import Counter
from collections.abc import Mapping

from v90.base.protocol import pct
from v90.base.report import table

from . import VERSION
from .absence import COVERED, LOST, QUIET, UNKNOWN
from .trial import WAYS

SCOPES = {
    "edits whole": "Lỗi lẻ, xem đủ",
    "edits limited": "Lỗi lẻ, bị giới hạn quyền",
    "outage whole": "Mất cụm, xem đủ",
    "outage limited": "Mất cụm, bị giới hạn quyền",
}
NAMES = {
    "chosen": "Chọn theo lý do",
    "fixed": "Mẫu cố định",
    "habit": "Thói quen học từ dev",
    "everything": "Xin tất cả",
}
REASONS = {
    LOST: "có thể mất bản ghi",
    COVERED: "nhiều khả năng không diễn ra",
    QUIET: "dấu vết đi kèm cũng không có",
    UNKNOWN: "không nói được",
}

INTRO = (
    "Mỗi hồ sơ bị làm hỏng ngẫu nhiên, rồi yêu cầu được đáp ứng bằng log sạch. Một yêu cầu là mở một loại "
    "bản ghi của một hồ sơ. Không có người tham gia: đây là số yêu cầu, không phải số phút."
)


def _num(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def _absence(rows: list) -> str:
    total: Counter = Counter()
    for _, why, there, n in rows:
        total[why, there] += n
    cells = [
        (
            REASONS[w],
            str(total[w, True] + total[w, False]),
            pct(total[w, True] / max(1, total[w, True] + total[w, False]), 1),
        )
        for w in REASONS
    ]
    return table(("Hệ thống nói", "Số lần", "Bước đó thật ra có diễn ra"), cells)


def markdown(result: Mapping) -> str:
    settled, asked = [], []
    for s, name in SCOPES.items():
        c, r = result["scopes"][s]["counts"], result["scopes"][s]["rates"]
        settled.append(
            (name, str(c["open"]), pct(r["already right"], 1), *(pct(r[f"{w} settled"], 1) for w in WAYS))
        )
        asked.append((name, *(_num(r[f"{w} per view"]) for w in WAYS)))
    checks = [
        (c["key"], c["claim"], "đạt" if c["held"] else "không đạt",
         "; ".join("–" if ci is None else f"[{_num(ci[0])}; {_num(ci[1])}]" for ci in c["intervals"].values()))
        for c in result["checks"]
    ]  # fmt: skip
    ways = [NAMES[w] for w in WAYS]
    return (
        "\n\n".join(
            [
                f"# v{VERSION} chọn việc tiếp theo · {result['split']} · {result['cases']} hồ sơ",
                INTRO,
                "## Tỉ lệ kiểm tra còn mở được giải quyết\n\n"
                + table(("Tình huống", "Kiểm tra còn mở", "Chưa hỏi gì đã đúng", *ways), settled),
                "## Số yêu cầu mỗi hồ sơ, đã gộp trùng\n\n" + table(("Tình huống", *ways), asked),
                "Ba cách sau mở bản ghi mà không xét người hỏi có quyền xem hay không.",
                "## Khi một bước không có bản ghi\n\n" + _absence(result["absence"]),
                "## Điều đã đặt trước\n\n"
                + table(("Mã", "Phát biểu", "Kết quả", "Khoảng 95% ở từng tình huống"), checks)
                + (
                    "\n\nTrên dev đây chỉ là mô tả: bộ chọn được dựng trên chính các hồ sơ này."
                    if result["split"] == "dev"
                    else ""
                ),
            ]
        )
        + "\n"
    )
