"""Which norms can become a check of a log. One table, read by every step from the draft to the rule.

Two things can be made of a norm. A reading only describes what the log shows (readings.py), and a rule
can find a case at fault (v10/rules.py). The draft asks for links when either is possible. A norm neither
supports keeps its place in the draft, with the reason.

In every norm the events keep the order of the law: `earlier` comes first in time, or would if the act
were done, and `later` second. The operator says which of them calls for the other:

NEEDS_BEFORE   shall do X before Y          Y calls for X
NOT_UNTIL      shall not do X before Y      X calls for Y. It never asks anybody to do X
DUE_AFTER      shall do Y within N of X     X calls for Y
NOT_WITHIN     shall not do Y within N of X
"""

import re
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from . import verify

ORDER, WINDOW, CONTENT = "order", "window", "content"
DUTY, BAN, RIGHT = "obligation", "prohibition", "right"
NEEDS_BEFORE, NOT_UNTIL, DUE_AFTER, NOT_WITHIN = ("needs before", "not until", "due after", "not within")
UNITS = ("day", "month", "year")
PUBLIC = ("Member State", "Member States", "competent authority", "Commission")
WORKING = re.compile(r"\b(?:working|business)\s+days?\b", re.IGNORECASE)
RUNNING = re.compile(r"\b(?:every|each|at least once|periodically|at all times)\b", re.IGNORECASE)


class Support(NamedTuple):
    operator: str | None  # of a rule; None when no rule can be made
    described: bool  # can a reading describe it
    why: str = ""  # why no rule


TABLE = {
    (ORDER, DUTY): Support(NEEDS_BEFORE, True),
    (ORDER, BAN): Support(NOT_UNTIL, False),
    (ORDER, RIGHT): Support(None, False, "Không phải nghĩa vụ hay điều cấm."),
    (WINDOW, DUTY): Support(DUE_AFTER, False),
    (WINDOW, BAN): Support(NOT_WITHIN, False),
    (WINDOW, RIGHT): Support(
        None, True, "Không phải nghĩa vụ hay điều cấm: dùng quyền muộn, hoặc không dùng, không vi phạm gì."
    ),
}
PAPER = "Nghĩa vụ về nội dung hoặc hình thức, phải đối chiếu chứng từ."
DEEMED = "Câu này chỉ nói khi nào coi như đã làm, không buộc ai làm gì."
STATE = "Nghĩa vụ của cơ quan nhà nước, không kiểm trên hồ sơ của ngân hàng."


def _outside(norm: Mapping) -> str | None:
    """Reasons that hold for a reading and for a rule alike."""
    if norm["kind"] == CONTENT:
        return PAPER
    if norm["modality"] == verify.DEEMING:
        return DEEMED
    if norm["bearer"] in PUBLIC:
        return STATE
    if (norm["kind"], norm["modality"]) not in TABLE:
        return f"Chưa hỗ trợ loại {norm['kind']} với {norm['modality']}."
    return None


def _limit(norm: Mapping) -> str:
    """What the limit says beyond "in good time" and the like, which set no date."""
    return verify.OPEN.sub("", norm["limit"]).strip(" ,")


def undescribed(norm: Mapping) -> str | None:
    """Why no reading can describe this norm."""
    if reason := _outside(norm):
        return reason
    if norm["modality"] == BAN:
        return "Bản thử chưa hỗ trợ điều cấm."
    if not TABLE[norm["kind"], norm["modality"]].described:
        return "Bản thử chỉ hỗ trợ nghĩa vụ về thứ tự và quyền có thời hạn."
    if norm["kind"] == ORDER and _limit(norm):
        return "Bản thử chưa hỗ trợ nghĩa vụ vừa có thứ tự vừa có thời hạn."
    if norm["kind"] == WINDOW and [u for _, u in verify.durations(norm["limit"])] != ["day"]:
        return "Bản thử chỉ tính thời hạn theo ngày."
    return _calendar(norm)


def _calendar(norm: Mapping) -> str | None:
    if norm["kind"] == WINDOW and any(verify.BOUNDED.search(norm.get(k, "")) for k in ("quote", "limit")):
        return "Có mốc sớm nhất, không thể kiểm chỉ bằng hạn cuối."
    if WORKING.search(norm["limit"]) or norm["kind"] == WINDOW and WORKING.search(norm["quote"]):
        return "Chưa tính được ngày làm việc, vì không có lịch nghỉ của từng nước."
    return None


def refusal(norm: Mapping) -> str | None:
    """Why no rule is made from this norm. A right is never a duty, so using it late breaks nothing."""
    if norm.get("problems"):
        return "Bộ kiểm đã từ chối bản nháp này."
    if reason := _outside(norm):
        return reason
    support = TABLE[norm["kind"], norm["modality"]]
    if support.operator is None:
        return support.why
    if not norm["earlier"] or not norm["later"]:
        return "Thiếu một trong hai sự kiện."
    if norm["kind"] == ORDER:
        if _limit(norm):  # "at least 14 days before" and "within 14 days before" mean the opposite
            return "Chưa hỗ trợ thứ tự kèm thời hạn."
        if support.operator == NOT_UNTIL and len(norm["earlier"]) > 1:
            return "Chưa hỗ trợ một câu cấm nhiều việc cùng lúc: tách mỗi việc thành một quy phạm."
        return None
    return _window(norm)


def _window(norm: Mapping) -> str | None:
    if len(norm["earlier"]) != 1:
        return "Chưa hỗ trợ thời hạn tính từ nhiều mốc."
    if verify.BACKWARDS.search(norm["quote"]):
        return "Chưa hỗ trợ thời hạn tính lùi từ một mốc."
    if [u in UNITS for _, u in verify.durations(_limit(norm))] != [True]:
        return "Chỉ hỗ trợ một thời hạn tính bằng ngày, tháng hoặc năm."
    if RUNNING.search(norm["limit"]):
        return "Chưa hỗ trợ nghĩa vụ lặp lại theo kỳ."
    return _calendar(norm)


def linkable(norm: Mapping) -> bool:
    """Is it worth asking which activities record its events?"""
    return undescribed(norm) is None or refusal(norm) is None


def operator(norm: Mapping) -> str | None:
    return None if refusal(norm) else TABLE[norm["kind"], norm["modality"]].operator


def calling(norm: Mapping, events: Sequence[str]) -> str:
    """The event that calls for the others, among events listed with the later one last."""
    return events[0 if operator(norm) in (NOT_UNTIL, DUE_AFTER) else -1]
