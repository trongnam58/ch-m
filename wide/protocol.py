"""What the wide run is checked against, fixed on 2026-12-23 before any new case was scored and
before D4 was opened. Claims and thresholds are those of `v90.protocol`, for the situations each
part measures. H8 and H9 need the case studies and are not repeated here.
"""

from collections.abc import Mapping

from v90 import evaluate
from v90 import protocol as p

FIXED = "2026-12-23"
OURS, OLD, BIT = p.OURS, p.OLD, p.BIT
_risk = ("statement_risk", lambda v: v[1] <= p.MAX_RISK)
_more = ("statement_risk", lambda v: v[1] <= p.MORE_RISK)
_gain = ("coverage", lambda v: v[0] > 0)
_NOISE = ("common", "extended", "rights_common", "rights_extended")


def _lean(scopes: tuple) -> object:
    def check(m: Mapping) -> tuple[str, bool]:
        rate = "leaning_accuracy"
        return p._each(m, scopes, lambda m, s: m["methods"]["all"][s][OURS][rate], lambda v: v >= p.MIN_LEAN)

    return check


def _checks(noisy: tuple, wider: tuple, limited: tuple) -> dict:
    return {
        "H1": p._interval("all", noisy, OURS, *_risk),
        "H2": p._interval("broken", wider, f"{OURS} - {OLD}", *_gain),
        "H3": p._interval("all", noisy, f"{OURS} - {OLD}", *_more),
        "H7a": p._interval("broken", limited, f"{BIT} - {OURS}", *_gain),
        "H7b": p._interval("all", limited, BIT, "statement_risk", lambda v: v[1] <= p.MAX_BIT),
        "H10": _lean(noisy),
    }


_whole = {name: check for name, _, _, check in p.HYPOTHESES}
CHECKS = {
    "clean": _checks(("rights",), ("rights",), ("rights",)) | {"H4": _whole["H4"]},
    "errors": _checks(_NOISE, ("common", *_NOISE[2:]), _NOISE[2:]) | {k: _whole[k] for k in ("H5", "H6")},
}


def judge(part: str, m: Mapping) -> list[dict]:
    out = []
    for name, claim, rule, _ in p.HYPOTHESES:
        if name in CHECKS[part]:
            observed, passed = CHECKS[part][name](m)
            out.append(
                {"key": name, "claim": claim, "rule": rule, "observed": observed, "passed": bool(passed)}
            )
    return out


# (scope, 0 all or 1 broken rules, arm) -> pairs, concluded, wrong of the external run, which the
# first batch of a part must repeat.
PUBLISHED = {
    "clean": {
        ("clean", 0, OLD): (13944, 13917, 0),
        ("clean", 0, OURS): (13944, 13840, 0),
        ("clean", 1, OURS): (5587, 5483, 0),
        ("rights", 0, OLD): (86278, 31412, 15),
        ("rights", 0, OURS): (86278, 27891, 14),
        ("rights", 1, OURS): (35037, 15433, 14),
        ("rights", 0, BIT): (86278, 85528, 14),
    },
    "errors": {
        ("common", 0, OLD): (260824, 156175, 781),
        ("common", 0, OURS): (260824, 205775, 977),
        ("extended", 0, OURS): (61779, 52024, 200),
        ("rights_common", 0, OURS): (260769, 71395, 521),
        ("rights_common", 0, BIT): (260769, 206541, 1184),
        ("rights_extended", 1, OURS): (24833, 10402, 69),
        ("plant_whole_recorded", 0, OURS): (1158, 486, 0),
        ("plant_role_recorded", 0, OURS): (1158, 105, 0),
        ("plant_damaged_recorded", 0, OURS): (1158, 368, 28),
        ("plant_damaged_role_recorded", 0, OURS): (1158, 87, 7),
        ("plant_damaged_missing", 0, OURS): (640, 12, 6),
    },
}


def differs(part: str, got: Mapping) -> list[str]:
    from .score import SCOPES

    names, out = list(evaluate.COUNTS), []
    total = got["cases"].sum(0)
    for (scope, group, arm), expected in PUBLISHED[part].items():
        row = total[SCOPES[part].index(scope), group, evaluate.ARMS.index(arm)]
        for name, then in zip(("pairs", "concluded", "wrong"), expected, strict=True):
            if (now := int(row[names.index(name)])) != then:
                out.append(f"{scope} {arm} {name}: {now} thay vì {then}")
    return out
