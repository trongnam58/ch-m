"""Hypotheses fixed on 2026-12-22, after the dev run and before D4. Never tuned on D4.

Each check reads metrics.json only. On dev the thresholds were chosen after seeing the
numbers, so dev values are descriptive; only D4 tests them. A failed check is reported
as failed, never re-specified.
"""

FIXED = "2026-12-22"
DELETION = ("F1", "F3", "F4", "F5", "F7", "F15")
STRESS = ("common", "extended")
MAX_RISK = 0.01
MAX_RISK_INCREASE = 0.005
MIN_CLEAN_COVERAGE = 0.95


def _pp(x):
    return "—" if x is None else f"{100 * x:+.2f}".replace(".", ",")


def _pct(x):
    return "—" if x is None else f"{100 * x:.2f}%".replace(".", ",")


def _ci(m, scope, other, field):
    return (m["bootstrap"][scope].get(f"v88 - {other}") or {}).get(field)


def _ci_text(ci):
    return "—" if ci is None else f"[{_pp(ci[0])}; {_pp(ci[1])}]"


def _proven_under_deletion(m):
    total = sum(m["monotonicity"][f]["proven"] for f in DELETION)
    wrong = sum(m["monotonicity"][f]["proven_wrong"] for f in DELETION)
    return f"{wrong}/{total}", total > 0 and wrong == 0  # no case, no test


def _risk_below(other):
    def check(m):
        cis = {s: _ci(m, s, other, "risk") for s in STRESS}
        ok = all(ci is not None and ci[1] < 0 for ci in cis.values())
        return "; ".join(f"{s} {_ci_text(ci)}" for s, ci in cis.items()), ok

    return check


def _absolute_risk(m):
    risks = {s: m["methods"][s]["v88"]["risk"] for s in STRESS}
    ok = all(r is not None and r <= MAX_RISK for r in risks.values())
    return "; ".join(f"{s} {_pct(r)}" for s, r in risks.items()), ok


def _more_coverage(other, risk_limit=None):
    def check(m):
        cov = {s: _ci(m, s, other, "coverage") for s in STRESS}
        risk = {s: _ci(m, s, other, "risk") for s in STRESS}
        ok = all(ci is not None and ci[0] > 0 for ci in cov.values())
        if risk_limit is not None:
            ok = ok and all(ci is not None and ci[1] <= risk_limit for ci in risk.values())
        text = "; ".join(
            f"{s} phủ {_ci_text(cov[s])}"
            + ("" if risk_limit is None else f", rủi ro {_ci_text(risk[s])}")
            for s in STRESS
        )
        return text, ok

    return check


def _clean(m):
    r = m["methods"]["clean"]["v88"]
    ok = r["wrong"] == 0 and r["coverage"] is not None and r["coverage"] >= MIN_CLEAN_COVERAGE
    return f"sai {r['wrong']}, phủ {_pct(r['coverage'])}", ok


def _checked_safer(m):
    parts, ok = [], True
    for s in STRESS:
        t = m["tiers"][s]
        rates = []
        for tier in ("CONDITIONAL_CHECKED", "CONDITIONAL_UNCHECKED"):
            row = t.get(tier, {})
            binary = row.get("binary", 0)
            rates.append(row.get("wrong", 0) / binary if binary else None)
        ok = ok and None not in rates and rates[0] <= rates[1]
        parts.append(f"{s} {_pct(rates[0])} ≤ {_pct(rates[1])}")
    return "; ".join(parts), ok


def _semantic(key):
    def check(m):
        h = m["hypotheses"][key]
        return f"{h['counterexamples']} phản ví dụ / {h['cases']} hồ sơ", h["cases"] > 0 and h["holds"]

    return check


HYPOTHESES = (
    ("H1", "PROVEN không sai trên các họ chỉ mất thông tin (F1, F3, F4, F5, F7, F15)",
     "số sai = 0", _proven_under_deletion),
    ("H2", "v8.8 ít rủi ro hơn SQL + 3 kiểm trên nhiễu thường gặp và mở rộng",
     "cận trên KTC 95% của Δ rủi ro < 0 ở cả hai nhóm", _risk_below("sql_checked")),
    ("H3", "Rủi ro của v8.8 thấp",
     f"rủi ro ≤ {_pct(MAX_RISK)} ở cả hai nhóm", _absolute_risk),
    ("H4", "Giả định theo từng kết luận phủ rộng hơn bác theo vết mà không thêm rủi ro",
     f"cận dưới KTC Δ phủ > 0 và cận trên KTC Δ rủi ro ≤ {_pp(MAX_RISK_INCREASE)} điểm",
     _more_coverage("abl_footprint", MAX_RISK_INCREASE)),
    ("H5", "v8.8 phủ rộng hơn quyết định v8.7",
     "cận dưới KTC 95% của Δ phủ > 0 ở cả hai nhóm", _more_coverage("v87")),
    ("H6", "Trên log sạch v8.8 không sai và ít khi bác nhầm",
     f"số sai = 0 và độ phủ ≥ {_pct(MIN_CLEAN_COVERAGE)}", _clean),
    ("H7", "Kết luận có mọi giả định đã kiểm an toàn hơn kết luận còn giả định mở",
     "tỉ lệ sai CHECKED ≤ UNCHECKED ở cả hai nhóm", _checked_safer),
    ("H-Z1", "Mọi offer được chấp nhận có CreditScore 0 thuộc hồ sơ Limit raise",
     "0 phản ví dụ trên log sạch", _semantic("H-Z1")),
    ("H-Z2", "Mọi hồ sơ RequestedAmount 0 không có A_Submitted",
     "0 phản ví dụ trên log sạch", _semantic("H-Z2")),
)


def judge(m):
    out = []
    for key, claim, rule, check in HYPOTHESES:
        observed, passed = check(m)
        out.append(
            {"key": key, "claim": claim, "rule": rule, "observed": observed, "passed": bool(passed)}
        )
    return out
