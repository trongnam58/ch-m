"""Tell an approved role whether a rule was broken, without the evidence.

A checker reads the whole log. A person who may not see what a rule needs gets one of three
messages: a breach, no breach, or no answer. That discloses something by design, so it
exists only for the (role, rule) pairs an administrator approved, separately from the
access policy and bound to it.

Asking every day would show on which day the answer changes, and that is the day of a
hidden event. So nobody hears an answer until WAIT days after the first event they see
themselves, a date that depends only on what they already see. The first person who hears
it fixes it for everyone, from the events up to their own date: answers that differ from
person to person would disclose more.

On a damaged log "no answer" itself tells something about the log. Grants marked `quiet`
give one message for "no breach" and "no answer", which discloses less and helps less.
"""

import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .base import rights
from .base.gate import SCORED
from .core.graph import DAY, key
from .logic.assumptions import NO, UNK
from .repair import when

WAIT = 120  # days; every dev case had ended by then
FOUND, CLEAR, SILENT = "breach", "no breach", "no answer"
QUIET = "breach not reported"  # CLEAR and SILENT as one message
SAY = {
    FOUND: "Bộ kiểm đọc toàn bộ nhật ký, chốt một lần: {} không đạt. Bằng chứng nằm ngoài quyền xem của bạn.",
    CLEAR: "Bộ kiểm đọc toàn bộ nhật ký, chốt một lần: {} đạt hoặc không áp dụng.",
    SILENT: "Bộ kiểm không có câu trả lời cho {}.",
    QUIET: "Bộ kiểm không báo vi phạm {}. Đây không phải lời xác nhận là đạt: có thể đạt, "
    "không áp dụng, hoặc bộ kiểm không kết luận được.",
}
# A breach may rest on a reading no expert has confirmed. It is named with the answer.
ONLINE = "gửi chỉ bằng kênh online có tính là đã gửi không"
READINGS = {
    "R05": (ONLINE,),
    "R07": (ONLINE,),
    "R09": (ONLINE,),
    "R12": ("cuộc gọi bị bỏ dở có tính là đã gọi không",),
    "R15": (ONLINE, "hạn 14 ngày có áp dụng cho hồ sơ hủy trước khi ký không"),
    "R16": (ONLINE, "hạn 30 ngày có áp dụng cho offer chưa ai ký không"),
    "R17": ("điểm tín dụng 0 của khoản nâng hạn mức có nghĩa là chưa ghi không",),
    "R20": ("số tiền yêu cầu 0 của hồ sơ do nhân viên tạo có nghĩa là chưa ghi không",),
}


@dataclass(frozen=True)
class Grants:
    """role -> rules it may hear about. Empty until an administrator fills it in."""

    rules: Mapping[str, frozenset]
    policy: str  # version of the access policy these grants belong to
    quiet: bool = False
    approved: str = ""

    def allows(self, policy: rights.Policy, access: rights.Access, code: str) -> bool:
        return (
            self.approved == digest(self)
            and self.policy == rights.version(policy)
            and access.purpose == rights.HANDLE
            and code in self.rules.get(access.role, ())
        )


NONE = Grants({}, "")


def dump(g: Grants) -> dict:
    rules = {r: sorted(k) for r, k in sorted(g.rules.items())}
    return {"rules": rules, "policy": g.policy, "quiet": g.quiet, "approved": g.approved}


def load(data: Mapping) -> Grants:
    if set(data) != {"rules", "policy", "quiet", "approved"} or not isinstance(data["rules"], dict):
        raise ValueError("Unexpected grant fields")
    if not isinstance(data["quiet"], bool):
        raise ValueError("quiet must be true or false")
    for role, codes in data["rules"].items():
        if not isinstance(codes, list) or not set(codes) <= set(SCORED):
            raise ValueError(f"Unknown rule in the grants of {role}")
    rules = {r: frozenset(k) for r, k in data["rules"].items()}
    return Grants(rules, str(data["policy"]), data["quiet"], str(data["approved"]))


def digest(g: Grants) -> str:
    return key({k: v for k, v in dump(g).items() if k != "approved"})


def version(g: Grants) -> str:
    return key(dump(g))


def propose(policy: rights.Policy) -> Grants:
    """An empty form for the administrator. Nothing is suggested, because this discloses."""
    return Grants({r: frozenset() for r in policy.roles}, rights.version(policy))


def approve(g: Grants) -> Grants:
    return load({**dump(g), "approved": digest(g)})


def due(seen: Sequence[Mapping]) -> int | None:
    """When a person may hear the answer. None if nothing they see has a time."""
    times = [t for r in seen if (t := when(r)) is not None]
    return min(times) + WAIT * DAY if times else None


def until(rows: Sequence[Mapping], end: int) -> list:
    """The log as it stood at `end`. An event without a time cannot be placed, so it stays."""
    return [r for r in rows if (t := when(r)) is None or t <= end]


def message(statement: str) -> str:
    return SILENT if statement == UNK else FOUND if statement == NO else CLEAR


class Fixed:
    """The first answer per case and rule. The file holds disclosed facts: protect it.

    shortcut: one process writes the file; use a database when several do.
    """

    def __init__(self, path: Path):
        self.path = path
        self.answers = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def get(self, case: str, code: str, make: Callable[[], str]) -> str:
        name = key(case, code)
        if name not in self.answers:
            self.answers = {**self.answers, name: make()}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.answers, sort_keys=True)
            self.path.write_text(text, encoding="utf-8", newline="\n")
        return self.answers[name]


def hushed(answer: str) -> str:
    return FOUND if answer == FOUND else QUIET


def say(code: str, answer: str) -> str:
    text = SAY[answer].format(code)
    if answer == FOUND and code in READINGS:
        text += f" Còn chờ chuyên gia xác nhận: {'; '.join(READINGS[code])}."
    return text


def waiting(code: str) -> str:
    return f"Bộ kiểm chỉ trả lời về {code} sau {WAIT} ngày kể từ sự kiện đầu tiên bạn được xem."


def now() -> int:
    return time.time_ns()
