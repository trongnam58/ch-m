"""Names of the measured situations and how a rate and an interval are written."""

SCOPES = ("rights", "common", "extended", "rights_common", "rights_extended")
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
