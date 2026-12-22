"""Hypotheses and cohort sizes fixed on 2026-12-22, after dev and before the external run.

Each check reads metrics.json only. The design and the thresholds were chosen on dev, so
dev values describe; the external cohort tests them. A failed check is reported as
failed, never re-specified. The simple baseline `rights_checked` answers only when the
viewer may see every type the rule reads and no needed fact is contradicted.
"""

from collections.abc import Callable, Mapping

FIXED = "2026-12-22"
# External cases: the first propose roles, the next are measured, and benchmark errors
# and case studies use the first of those.
POLICY_CASES, CASES, ERROR_CASES = 1500, 1000, 300
SCOPES = ("rights", "common", "extended", "rights_common", "rights_extended")
MAX_RISK = 0.01
MORE_RISK = 0.0025
MIN_FALSE = 0.05
MIN_LEAN = 0.8
MIN_QUEUE = 0.7
FEWER_FOUND = 0.02
LESS_PRECISE = 0.05
OURS, STRICT = "v89_0.5%", "v89_0.25%"
NAMES = {
    "clean": "log sạch",
    "rights": "thiếu quyền",
    "common": "lỗi F1–F9",
    "extended": "lỗi F10–F18",
    "rights_common": "thiếu quyền + F1–F9",
    "rights_extended": "thiếu quyền + F10–F18",
}


def pct(x: float | None, digits: int = 2) -> str:
    return "—" if x is None else f"{100 * x:.{digits}f}%".replace(".", ",")


def span(ci: list | None) -> str:
    return "—" if ci is None else f"[{pct(ci[0])}; {pct(ci[1])}]"


def _each(m: Mapping, value: Callable, good: Callable) -> tuple[str, bool]:
    got = {s: value(m, s) for s in SCOPES}
    text = "; ".join(f"{NAMES[s]} {span(v) if isinstance(v, list) else pct(v)}" for s, v in got.items())
    return text, all(v is not None and good(v) for v in got.values())


def _interval(key, value, good):
    return lambda m: _each(m, lambda m, s: m["intervals"][s][key][value], good)


def _coverage(arm, base):
    return _interval(f"{arm} - {base}", "coverage", lambda v: v[0] > 0)


def _found(m):
    text, recall = _interval(f"{OURS} - v88", "found", lambda v: v[0] >= -FEWER_FOUND)(m)
    more, precision = _interval(f"{OURS} - v88", "found_precision", lambda v: v[0] >= -LESS_PRECISE)(m)
    return f"thu hồi: {text}. Chính xác: {more}", recall and precision


def _filtering(m):
    ci = m["intervals"]["rights"]["sql"]["risk"]
    return f"tỉ lệ sai {span(ci)}", ci is not None and ci[0] >= MIN_FALSE


def _no_leak(m):
    s = m["studies"]["leaks"]
    changed, n = s.get("answers changed", 0), s["rewrites"]
    label = s.get("label pairs changed", 0) / s["label pairs"]
    return f"{changed}/{n} câu trả lời đổi; nhãn toàn log đổi ở {pct(label)} cặp", changed == 0 < label


def _blame(m):
    s = m["studies"]["blame"]
    a, b, n = s["declared"], s["undeclared"], s["views"]
    return f"khai báo {a}/{n}; không khai báo {b}/{n}", a / n <= 0.1 < b / n


def _graph(m):
    s = m["studies"]["retrieval"]
    late = s.get("late forbidden", 0) / s["late held"]
    ok = s["equal"] == s["queries"] and not s.get("early forbidden", 0) and late > 0
    return (
        f"trùng {s['equal']}/{s['queries']}; sự kiện cấm trong tập làm việc: "
        f"kiểm từng bước {s.get('early forbidden', 0)}, lọc cuối {pct(late)}",
        ok,
    )


def _leaning(m):
    def share(m, s):
        o = m["open"][s]
        return o["leaning_right"] / o["leaning"] if o["leaning"] else None

    return _each(m, share, lambda v: v >= MIN_LEAN)


def _early(m):
    return _each(m, lambda m, s: m["open"][s]["queue"]["20%"], lambda v: v >= MIN_QUEUE)


def _order(m):
    pairs = {s: (m["open"][s]["queue"]["20%"], m["open"][s]["queue_simple"]["20%"]) for s in SCOPES}
    text = "; ".join(f"{NAMES[s]} {pct(a, 1)} so với {pct(b, 1)}" for s, (a, b) in pairs.items())
    return text, all(None not in (a, b) and a > b for a, b in pairs.values())


HYPOTHESES = (
    (
        "H1",
        "Lọc log theo quyền rồi mới kiểm gây kết luận sai",
        f"cận dưới KTC 95% của tỉ lệ sai ≥ {pct(MIN_FALSE, 0)}",
        _filtering,
    ),
    (
        "H2",
        "Ở mức đặt 0,5%, v8.9 sai không quá 1% trên mọi câu kết luận, kể cả câu không áp dụng",
        f"cận trên KTC 95% của tỉ lệ sai trên mọi câu ≤ {pct(MAX_RISK, 0)} mỗi tình huống",
        _interval(OURS, "statement_risk", lambda v: v[1] <= MAX_RISK),
    ),
    (
        "H3a",
        "Ở mức đặt 0,5%, v8.9 phủ rộng hơn tầng v8.8",
        "cận dưới KTC 95% của Δ phủ > 0 mỗi tình huống",
        _coverage(OURS, "v88"),
    ),
    (
        "H3b",
        "Ở mức đặt 0,5%, v8.9 phủ rộng hơn mốc đủ quyền và không có dấu hiệu lỗi",
        "cận dưới KTC 95% của Δ phủ > 0 mỗi tình huống",
        _coverage(OURS, "rights_checked"),
    ),
    (
        "H4a",
        "Ở mức đặt 0,25%, v8.9 vẫn phủ rộng hơn tầng v8.8",
        "cận dưới KTC 95% của Δ phủ > 0 mỗi tình huống",
        _coverage(STRICT, "v88"),
    ),
    (
        "H4b",
        "Ở mức đặt 0,25%, v8.9 không rủi ro hơn tầng v8.8",
        f"cận trên KTC 95% của Δ tỉ lệ sai ≤ {pct(MORE_RISK)} mỗi tình huống",
        _interval(f"{STRICT} - v88", "risk", lambda v: v[1] <= MORE_RISK),
    ),
    (
        "H5",
        "Phần bị giấu không ảnh hưởng câu trả lời, còn nhãn tính trên toàn log thì có",
        "0 câu trả lời đổi khi sửa phần bị giấu; nhãn toàn log có đổi",
        _no_leak,
    ),
    (
        "H6",
        "Khai báo phần bị giấu thì hệ thống không đổ lỗi cho nhật ký",
        "≤ 10% góc nhìn trên log sạch bị báo lỗi nhật ký; không khai báo thì > 10%",
        _blame,
    ),
    (
        "H7",
        "Duyệt đồ thị có kiểm quyền từng bước không giữ sự kiện cấm và cho cùng kết quả với SQL",
        "trùng 100%; 0 sự kiện cấm; lọc cuối có giữ",
        _graph,
    ),
    (
        "H8",
        f"Dự đoán nghiêng về đúng từ {pct(MIN_LEAN, 0)} trở lên",
        f"đúng ≥ {pct(MIN_LEAN, 0)} mỗi tình huống",
        _leaning,
    ),
    (
        "H9a",
        "Hàng đợi đưa phần lớn vi phạm lên đầu",
        f"20% đầu chứa ≥ {pct(MIN_QUEUE, 0)} vi phạm, mỗi tình huống",
        _early,
    ),
    (
        "H9b",
        "Hàng đợi hơn mọi thứ tự chỉ dựa vào mã quy tắc và kết quả SQL",
        "20% đầu chứa nhiều vi phạm hơn thứ tự đơn giản tốt nhất, mỗi tình huống",
        _order,
    ),
    (
        "H10",
        "Kể cả dự đoán nghiêng về, v8.9 nêu được không ít vi phạm hơn v8.8 và không kém chính xác hơn nhiều",
        f"cận dưới KTC 95% của Δ thu hồi ≥ -{pct(FEWER_FOUND, 0)} và của Δ chính xác ≥ "
        f"-{pct(LESS_PRECISE, 0)}, mỗi tình huống",
        _found,
    ),
)


def judge(m: Mapping) -> list[dict]:
    out = []
    for name, claim, rule, check in HYPOTHESES:
        observed, passed = check(m)
        out.append({"key": name, "claim": claim, "rule": rule, "observed": observed, "passed": bool(passed)})
    return out
