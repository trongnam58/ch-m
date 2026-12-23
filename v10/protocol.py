"""What was fixed before v10 was run on the 3,000 cases of cases.py. Written on dev, where the selector
was built. Every way of asking is judged by the same plain SQL control. A case passed to another role
costs one request for the passing and one for the record that role asks for.

Each line names one number of `trial.summary` and a bound for the 95% interval over cases. The
bounds are about requests on simulated damage. They say nothing about people's time or about law.
"""

from collections.abc import Mapping

VIEWS = ("edits whole", "edits limited", "outage whole", "outage limited")
CHECKS = (
    # key, claim, scopes, rate, bound on the lower end of the interval
    (
        "N1",
        "Việc đầu tiên chọn theo lý do (cả lần chuyển người) giải quyết nhiều hơn mẫu cố định",
        VIEWS,
        "settled more than fixed",
        0.0,
    ),
    ("N2", "và không kém thói quen học từ dev quá 1 điểm phần trăm", VIEWS, "settled more than habit", -0.01),
    ("N3", "và cần ít yêu cầu hơn thói quen", VIEWS, "requests fewer than habit", 0.0),
    ("N4", "Ở người bị giới hạn quyền, báo vi phạm đúng trên 90%", VIEWS[1::2], "confirm right", 0.90),
)


def judge(result: Mapping) -> list[dict]:
    out = []
    for key, claim, scopes, rate, bound in CHECKS:
        spans = {s: result["scopes"][s]["intervals"][rate] for s in scopes}
        held = all(ci is not None and ci[0] > bound for ci in spans.values())
        out.append({"key": key, "claim": claim, "bound": bound, "intervals": spans, "held": held})
    return out
