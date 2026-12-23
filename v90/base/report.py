"""Names of the error families and small helpers for tables in a report."""

from .protocol import pct

FAMILY = {
    "F1": "Xóa sự kiện",
    "F2": "Chuyển liên kết sang offer khác",
    "F3": "Đổi complete sang schedule",
    "F4": "Xóa mốc thời gian",
    "F5": "Xóa kỳ hạn khi tạo offer",
    "F6": "Lặp sự kiện, vòng đời mâu thuẫn",
    "F7": "Mất sự kiện, liên kết và thời gian",
    "F8": "Đổi liên kết chấp nhận và hoàn trả",
    "F9": "Đổi liên kết chấp nhận, xóa hoàn trả",
    "F10": "Đảo CreditScore",
    "F11": "Đảo MonthlyCost hoặc OfferedAmount",
    "F12": "Dời giờ cuộc gọi trước hồ sơ",
    "F14": "Lệch RequestedAmount trên A_Concept",
    "F15": "Xóa trọn một offer",
    "F18": "Tráo liên kết giữa hai offer",
}


def num(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def share(a: int, b: int, digits: int = 1) -> str:
    return pct(a / b if b else None, digits)


def table(header: tuple, rows: list) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(out + ["| " + " | ".join(map(str, r)) + " |" for r in rows])
