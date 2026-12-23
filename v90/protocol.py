"""Hypotheses and cohort sizes fixed on 2026-12-23, after dev and before the external run.

Each check reads metrics.json only. The design and the thresholds were chosen on dev, so
dev values describe; the external cohort tests them. A failed check is reported as failed,
never re-specified. "Broken" rules are those with a real violation in the dev logs.
"""

from collections.abc import Callable, Mapping, Sequence

from .base import protocol as protocol89
from .base.protocol import pct, span

FIXED = "2026-12-23"
# External cases: the first propose roles, as many as on dev, because more cases make wider
# roles. The next are measured; errors, planted violations and studies use the first of those.
POLICY_CASES, CASES, ERROR_CASES = 125, 1000, 300
OURS, OLD, BIT = "v90_0.5%", "v89", "v90+bit"
NOISY = protocol89.SCOPES
RIGHTS = ("rights", "rights_common", "rights_extended")
WIDER = ("common", *RIGHTS)
LOST = {
    "lost_instant": "mất một thời khắc",
    "lost_three_instants": "mất ba thời khắc",
    "lost_window": "mất một khoảng thời gian",
    "lost_tail": "mất phần cuối",
    "lost_type": "mất một loại sự kiện",
    "lost_source_A": "mất nguồn A",
    "lost_source_O": "mất nguồn O",
    "lost_source_W": "mất nguồn W",
}
PLANTED = {
    f"plant_{view}_{show}": f"{name}, {seen}"
    for view, name in (
        ("whole", "log đủ"),
        ("role", "thiếu quyền"),
        ("damaged", "log hỏng"),
        ("damaged_role", "log hỏng + thiếu quyền"),
    )
    for show, seen in (("recorded", "log có ghi"), ("missing", "chỉ thiếu sự kiện"))
}
RECORDED = tuple(s for s in PLANTED if s.endswith("recorded"))
NAMES = protocol89.NAMES
EVERY = {**NAMES, **LOST, **PLANTED}
MAX_RISK, MAX_LOST, MAX_BIT, MORE_RISK, MIN_LEAN = 0.01, 0.02, 0.02, 0.0025, 0.8


def _each(m: Mapping, scopes: Sequence[str], value: Callable, good: Callable) -> tuple[str, bool]:
    got = {s: value(m, s) for s in scopes}
    text = "; ".join(f"{EVERY[s]} {span(v) if isinstance(v, list) else pct(v)}" for s, v in got.items())
    return text, all(v is not None and good(v) for v in got.values())


def _interval(group: str, scopes: Sequence[str], arm: str, rate: str, good: Callable) -> Callable:
    return lambda m: _each(m, scopes, lambda m, s: m["intervals"][group][s][arm][rate], good)


def _no_comfort(m):
    """No planted violation is called satisfied or likely satisfied on a sound log."""
    n = bad = 0
    for s in PLANTED:
        if "damaged" not in s:
            r = m["methods"]["all"][s][OURS]
            n, bad = n + r["violations"], bad + r["missed"] + r["soothed"]
    return f"{bad}/{n} vi phạm cài thêm bị nói là đạt, nghiêng về đạt hoặc không áp dụng", bad == 0 < n


def _no_leak(m):
    s = m["studies"]["leaks"]
    changed = s.get("answers changed", 0)
    return f"{changed}/{s['rewrites']} câu trả lời đổi", changed == 0


def _quieter(m):
    text, good = [], True
    for log, name in (("clean", "log sạch"), ("damaged", "log hỏng")):
        three, quiet = (m["leak"][log][k]["bits"][0] for k in ("three messages", "quiet"))
        text.append(f"{name} {three:.2f} so với {quiet:.2f} bit".replace(".", ","))
        good &= quiet <= three + 0.05
    return "; ".join(text), good and quiet < three


HYPOTHESES = (
    (
        "H1",
        "v9.0 sai không quá 1% trên mọi câu kết luận, 21 quy tắc",
        f"cận trên KTC 95% ≤ {pct(MAX_RISK, 0)} mỗi tình huống",
        _interval("all", NOISY, OURS, "statement_risk", lambda v: v[1] <= MAX_RISK),
    ),
    (
        "H2",
        "Trên các quy tắc có vi phạm thật, v9.0 phủ rộng hơn v8.9 khi mất sự kiện hoặc thiếu quyền",
        "cận dưới KTC 95% của Δ phủ > 0 ở F1–F9 và ba tình huống thiếu quyền",
        _interval("broken", WIDER, f"{OURS} - {OLD}", "coverage", lambda v: v[0] > 0),
    ),
    (
        "H3",
        "Phủ rộng hơn không kéo theo sai nhiều hơn v8.9",
        f"cận trên KTC 95% của Δ tỉ lệ sai trên mọi câu ≤ {pct(MORE_RISK)}, 21 quy tắc",
        _interval("all", NOISY, f"{OURS} - {OLD}", "statement_risk", lambda v: v[1] <= MORE_RISK),
    ),
    (
        "H4",
        "Sự kiện mất cùng lúc không làm v9.0 sai nhiều, kể cả kiểu mất chưa từng học",
        f"cận trên KTC 95% của tỉ lệ sai trên mọi câu ≤ {pct(MAX_LOST, 0)} mỗi kiểu mất",
        _interval("all", tuple(LOST), OURS, "statement_risk", lambda v: v[1] <= MAX_LOST),
    ),
    (
        "H5",
        "Khi log không hỏng, không vi phạm nào bị trấn an",
        "0 vi phạm cài thêm bị nói là đạt, nghiêng về đạt hoặc không áp dụng",
        _no_comfort,
    ),
    (
        "H6",
        "Vi phạm mà log có ghi được v9.0 nêu ra nhiều hơn v8.9",
        "cận dưới KTC 95% của Δ (kết luận hoặc nghiêng về không đạt) > 0 mỗi góc nhìn",
        _interval("all", RECORDED, f"{OURS} - {OLD}", "found", lambda v: v[0] > 0),
    ),
    (
        "H7a",
        "Câu trả lời của bộ kiểm làm tăng độ phủ cho người thiếu quyền",
        "cận dưới KTC 95% của Δ phủ > 0 so với chính v9.0, quy tắc có vi phạm thật, khi ba câu không gộp",
        _interval("broken", RIGHTS, f"{BIT} - {OURS}", "coverage", lambda v: v[0] > 0),
    ),
    (
        "H7b",
        "Câu trả lời của bộ kiểm hiếm khi sai",
        f"cận trên KTC 95% của tỉ lệ sai trên mọi câu ≤ {pct(MAX_BIT, 0)}, 21 quy tắc",
        _interval("all", RIGHTS, BIT, "statement_risk", lambda v: v[1] <= MAX_BIT),
    ),
    (
        "H8",
        "Gộp hai câu của bộ kiểm làm lộ ít hơn",
        "số bit giảm trên log hỏng, và không tăng quá 0,05 trên log sạch",
        _quieter,
    ),
    (
        "H9",
        "Phần bị giấu không ảnh hưởng câu trả lời riêng của người hỏi",
        "0 câu trả lời đổi khi sửa phần bị giấu",
        _no_leak,
    ),
    (
        "H10",
        f"Dự đoán nghiêng về đúng từ {pct(MIN_LEAN, 0)} trở lên",
        f"đúng ≥ {pct(MIN_LEAN, 0)} mỗi tình huống, giữ ngưỡng của v8.9",
        lambda m: _each(
            m,
            NOISY,
            lambda m, s: m["methods"]["all"][s][OURS]["leaning_accuracy"],
            lambda v: v >= MIN_LEAN,
        ),
    ),
)


def judge(m: Mapping) -> list[dict]:
    out = []
    for name, claim, rule, check in HYPOTHESES:
        observed, passed = check(m)
        out.append({"key": name, "claim": claim, "rule": rule, "observed": observed, "passed": bool(passed)})
    return out
