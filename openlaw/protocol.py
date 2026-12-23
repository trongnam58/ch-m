"""Hypotheses for the external run. Thresholds are never moved after that run.

The layer was designed on dev, so dev values describe. A failed check is reported as failed.
L1 and L2 failed on dev under F10-F18 and are kept as they were. L5 was added after seeing that,
before the external run: the errors there were errors of v9.0 that a note cannot see.
"""

from collections.abc import Callable, Mapping, Sequence

from v90.base.protocol import NAMES, pct, span

from .layer import DEPENDS, HOLDS, LOG_ONLY

FIXED = "2026-12-23"
# As H1 of v9.0 for what a person may rely on; as H7b for a pointer to a question.
MAX_HOLDS, MAX_DEPENDS, MIN_LOG_ONLY, MIN_SETTLED, MAX_ADDED = 0.01, 0.02, 0.5, 0.6, 0.005
FIRST = ("Q2", "Q1", "Q4")  # the order found on dev
EVERY = tuple(NAMES)
DAMAGED = ("common",)


def _upper(status: str, most: float) -> Callable:
    def check(m: Mapping) -> tuple[str, bool]:
        got = {s: m["scopes"][s]["intervals"].get(f"{status} wrong") for s in EVERY}
        text = "; ".join(f"{NAMES[s]} {span(v)}" for s, v in got.items())
        return text, all(v is not None and v[1] <= most for v in got.values())

    return check


def _adds_little(m: Mapping) -> tuple[str, bool]:
    names = {HOLDS: "không ra vi phạm", DEPENDS: "tùy cách hiểu"}
    got = {(s, x): m["scopes"][s]["intervals"].get(f"{x} added") for s in EVERY for x in names}
    text = "; ".join(f"{NAMES[s]}, {names[x]} {span(v)}" for (s, x), v in got.items())
    return text, all(v is not None and v[1] <= MAX_ADDED for v in got.values())


def _not_a_conclusion(m: Mapping) -> tuple[str, bool]:
    got = {s: m["scopes"][s]["intervals"].get(f"{LOG_ONLY} wrong") for s in DAMAGED}
    text = "; ".join(f"{NAMES[s]} {span(v)}" for s, v in got.items())
    return text, all(v is not None and v[0] >= MIN_LOG_ONLY for v in got.values())


def _few_questions(m: Mapping) -> tuple[str, bool]:
    """Pairs that need no question are left out, or they would pass the check by themselves."""
    o = m["order"]
    settled, open_ = o["first"] - o["settled"], o["pairs"] - o["settled"]
    share = settled / open_ if open_ else 0.0
    return f"{settled}/{open_} ({pct(share, 1)})", share >= MIN_SETTLED


HYPOTHESES: Sequence[tuple[str, str, str, Callable]] = (
    (
        "L1",
        "Khi hệ thống nói không cách hiểu nào ra vi phạm, điều đó đúng",
        f"cận trên KTC 95% của tỉ lệ sai ≤ {pct(MAX_HOLDS, 0)} mỗi tình huống",
        _upper(HOLDS, MAX_HOLDS),
    ),
    (
        "L2",
        "Khi hệ thống nói kết luận tùy cách hiểu, điều đó đúng",
        f"cận trên KTC 95% của tỉ lệ sai ≤ {pct(MAX_DEPENDS, 0)} mỗi tình huống",
        _upper(DEPENDS, MAX_DEPENDS),
    ),
    (
        "L3",
        "Trên log hỏng, vi phạm ở mọi cách hiểu không đủ tin để kết luận",
        f"cận dưới KTC 95% của tỉ lệ sai ≥ {pct(MIN_LOG_ONLY, 0)} ở lỗi F1–F9",
        _not_a_conclusion,
    ),
    (
        "L4",
        f"Ba câu hỏi đầu theo thứ tự chọn trên dev ({', '.join(FIRST)}) làm rõ phần lớn các cặp còn tùy cách hiểu",
        f"≥ {pct(MIN_SETTLED, 0)} số cặp tùy cách hiểu, trên log sạch",
        _few_questions,
    ),
    (
        "L5",
        "Lớp này hầu như không thêm lỗi: nhãn chỉ sai khi kết luận của v9.0 đã sai",
        f"cận trên KTC 95% của tỉ lệ nhãn sai dù v9.0 đúng ≤ {pct(MAX_ADDED, 1)} mỗi tình huống, cả hai nhãn",
        _adds_little,
    ),
)


def judge(m: Mapping) -> list[dict]:
    out = []
    for key, text, rule, check in HYPOTHESES:
        got, ok = check(m)
        out.append({"key": key, "text": text, "rule": rule, "got": got, "ok": bool(ok)})
    return out
