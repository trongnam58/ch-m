"""Facts about one finding, a plain text built from them, and a check for rewordings.

`packet` holds short Vietnamese facts, each with a name. Everything in it comes from the
viewer's own part of the case, the public policy or public law. The template text is the
facts themselves. A language model may choose their order, join them and put a phrase from
CONNECTORS around them. `check` refuses anything else: inside a fact even a comma or a
harmless word can turn the meaning ("không đạt" against "không, đạt").
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from random import Random

from ..core.graph import CREATE
from ..core.meaning import describe
from ..logic.assumptions import (
    ALL,
    COMPLETE,
    LINKED,
    NO,
    OFF,
    OFFER,
    SEMANTICS,
    TIMED,
    UNIQUE,
    VALUED,
    YES,
    kind,
    subject,
)
from . import ask, gate
from .judge import Finding

SAY = {YES: "đạt", NO: "không đạt", OFF: "không áp dụng cho hồ sơ này"}
SCOPE = "Đây là kiểm tra kỹ thuật trên nhật ký, chưa phải kết luận pháp lý."
SHORT = {
    "R01": "tạo hồ sơ trước khi hình thành",
    "R02": "không chờ xử lý sau khi từ chối",
    "R03": "chờ xử lý ngay sau khi chấp nhận offer",
    "R04": "tạo offer ngay trước khi xác nhận tạo",
    "R05": "gửi offer sau khi tạo xong",
    "R06": "offer được chấp nhận chưa từng bị từ chối",
    "R07": "gửi offer trước khi chấp nhận",
    "R08": "có offer sau khi chấp nhận hồ sơ",
    "R09": "gửi offer sau khi tạo",
    "R10": "không vừa hủy vừa chờ xử lý",
    "R11": "hủy offer còn mở khi hủy hồ sơ",
    "R12": "gọi khách trước khi xác nhận hồ sơ",
    "R13": "chấp nhận hồ sơ nâng hạn mức",
    "R14": "số tiền offer dương",
    "R15": "gửi offer trong 14 ngày trước khi hủy hồ sơ",
    "R16": "gửi offer trong 30 ngày trước khi hủy offer",
    "R17": "điểm tín dụng dương",
    "R18": "số kỳ trả nợ dương",
    "R19": "offer được chấp nhận có đánh dấu chọn",
    "R20": "số tiền yêu cầu dương",
    "R21": "chi phí tháng dương",
    "R22": "hủy offer còn mở trong 30 ngày",
}
READING = {
    "P-R12-ABORT": "cuộc gọi bị bỏ dở có tính là chưa gọi không",
    "P-R17-LR": "điểm tín dụng 0 của khoản nâng hạn mức có nghĩa là thiếu kiểm tra không",
    "P-R20-STAFF": "số tiền yêu cầu 0 của hồ sơ do nhân viên tạo có phải số thật không",
}
PHRASE = {
    COMPLETE: "có mất sự kiện {} không",
    TIMED: "giờ của {}",
    UNIQUE: "bản ghi trùng của {}",
    LINKED: "liên kết offer của {}",
    VALUED: "giá trị {}",
}
SHOWN = {
    ask.VERDICT: ("verdict", "basis", "scope"),
    ask.WHY: ("verdict", "rule", "evidence", "basis", "hidden", "doubt", "open", "scope"),
    ask.MISSING: ("verdict", "hidden", "doubt", "open", "route"),
    ask.WHO: ("verdict", "hidden", "route"),
    ask.LAW: ("rule", "law", "scope"),
    ask.OVERVIEW: ("counts", "failed", "first", "scope"),
}
MOST = 5  # items named in one sentence

# Phrases that may stand before or between facts. Each was read for meaning: none negates,
# hedges, names a source or links a cause.
CONNECTORS = (
    "và",
    "tuy nhiên",
    "ngoài ra",
    "bên cạnh đó",
    "lưu ý",
    "xin lưu ý",
    "hiện tại",
    "với hồ sơ này",
    "trong hồ sơ này",
)


@lru_cache(maxsize=1)
def _law() -> dict:
    return describe()


def _percent(p: float) -> str:
    return f"{int(100 * p + 1e-9)}%"  # rounded down, never overstated


def _listed(items: Iterable[str]) -> str:
    items = list(items)
    more = f"; và {len(items) - MOST} mục khác" if len(items) > MOST else ""
    return "; ".join(items[:MOST]) + more


def _phrase(a: str) -> str:
    k, s = kind(a), subject(a)
    if k == SEMANTICS:
        return READING[s]
    if s == OFFER:
        return "có mất cả một offer không"
    return PHRASE[k].format("bất kỳ loại nào" if s == ALL else s)


def hidden_types(f: Finding, withheld: frozenset) -> frozenset:
    """Activity types behind the hidden facts of a finding."""
    subjects = {subject(a) for a in f.hidden}
    if ALL in subjects:
        return withheld
    return frozenset(CREATE if s == OFFER else s for s in subjects)


def _basis(f: Finding, level: str, p: float | None) -> str | None:
    if f.rule not in gate.SCORED:
        return "Kiểm tra này chưa có đáp án tham chiếu nên không được kết luận."
    if level != gate.CONCLUDED:
        return None
    if f.supported:
        return "Không điều kiện nào của kết luận bị che hoặc bị nghi sai."
    return (
        "Đây là ước lượng từ hồ sơ khác, vì còn điều kiện bị che hoặc bị nghi sai. "
        f"Xác suất đúng {_percent(p)}."
    )


def _verdict(code: str, level: str, statement: str, p: float | None) -> str:
    if level == gate.CONCLUDED:
        return f"{code} {SAY[statement]}."
    if level == gate.LEANING:
        return f"{code} chưa đủ căn cứ, nghiêng về {SAY[statement]} với xác suất {_percent(p)}."
    return f"{code} chưa rõ."


def _when(days: Sequence[int | None]) -> str:
    known = sorted(d for d in days if d is not None)
    if not known:
        return "không rõ ngày"
    return f"ngày {known[0]}" + (f" đến {known[-1]}" if known[-1] > known[0] else "")


def _evidence(events: Mapping[str, Sequence[int | None]]) -> str:
    if not events:
        return "Phần được xem không có sự kiện nào mà kiểm tra cần đọc."
    parts = [f"{a} {len(d)} lần, {_when(d)}" for a, d in sorted(events.items())]
    return f"Phần được xem có: {_listed(parts)}."


def packet(
    f: Finding,
    level: tuple,
    events: Mapping[str, Sequence[int | None]],
    withheld: frozenset,
    able: Sequence[str],
    references: Sequence[str],
) -> dict:
    """`events`: day of each visible event the rule reads, counted from the first event in
    view (None without a usable time). `able`: roles that may see everything missing."""
    law = _law()[f.rule]
    name, statement, p = level
    hidden = sorted(hidden_types(f, withheld))
    route = None
    if hidden:
        route = (
            f"Vai trò xem được phần còn thiếu: {', '.join(able)}."
            if able
            else "Không vai trò nào xem được trọn phần còn thiếu. Cần người kiểm toán được chỉ định."
        )
    cited = f" Dẫn chiếu tới {', '.join(references)}." if references else ""
    facts = {
        "verdict": _verdict(f.rule, name, statement, p),
        "basis": _basis(f, name, p),
        "rule": f"{f.rule} kiểm tra: {law['observed']}",
        "evidence": _evidence(events),
        "hidden": f"Quyền hiện tại không gồm: {_listed(hidden)}. Không rõ phần đó có gì." if hidden else None,
        "doubt": f"Nhật ký có dấu hiệu lỗi: {_listed(sorted(map(_phrase, f.doubted)))}."
        if f.doubted
        else None,
        "open": f"Chưa kiểm được: {_listed(sorted(map(_phrase, f.open)))}." if f.open else None,
        "route": route,
        "law": f"Căn cứ {law['clause']}, Chỉ thị 2008/48/EC.{cited} {law['missing']}",
        "scope": SCOPE,
    }
    return {
        "rule": f.rule,
        "level": name,
        "statement": statement,
        "probability": None if p is None else round(p, 4),
        "facts": {k: v for k, v in facts.items() if v},
    }


def overview(levels: Mapping[str, tuple], risk: Mapping[str, float]) -> dict:
    """The whole case. `risk` ranks what is still open by the chance of a violation."""
    done = {k: s for k, (name, s, _) in levels.items() if name == gate.CONCLUDED}
    count = {v: sum(s == v for s in done.values()) for v in SAY}
    failed = [f"{k} {SHORT[k]}" for k, s in sorted(done.items()) if s == NO]
    first = sorted((k for k in levels if k not in done), key=lambda k: (-risk.get(k, 0), k))
    facts = {
        "counts": f"{len(levels)} kiểm tra: {count[YES]} đạt, {count[NO]} không đạt, "
        f"{count[OFF]} không áp dụng, {len(first)} chưa kết luận.",
        "failed": f"Không đạt: {_listed(failed)}." if failed else None,
        "first": f"Nên kiểm trước: {_listed(f'{k} {SHORT[k]}' for k in first[:MOST])}." if first else None,
        "scope": SCOPE,
    }
    return {"rule": None, "facts": {k: v for k, v in facts.items() if v}}


def chosen(packet_: Mapping, intent: str) -> list[str]:
    return [k for k in SHOWN[intent] if k in packet_["facts"]]


def narrate(packet_: Mapping, intent: str) -> list[dict]:
    return [{"facts": [k], "text": packet_["facts"][k]} for k in chosen(packet_, intent)]


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _pattern(facts: Iterable[str]) -> str:
    """The facts in this order, word for word, with connectors only before and between."""
    opener = rf"(?:(?:{'|'.join(CONNECTORS)})[,:]? )"
    between = rf"(?:[.,;] {opener}?| {opener})"
    return f"{opener}?{between.join(re.escape(_plain(f).rstrip('.')) for f in facts)}\\.?"


def check(sentences: object, packet_: Mapping, intent: str) -> list[str]:
    """Reasons to reject; empty when the text holds exactly the facts of this intent."""
    if not isinstance(sentences, list) or not sentences:
        return ["no sentences"]
    facts, cited, out = packet_["facts"], [], []
    for i, s in enumerate(sentences):
        if (
            not isinstance(s, dict)
            or set(s) != {"facts", "text"}
            or not isinstance(s["text"], str)
            or not isinstance(s["facts"], list)
            or not s["facts"]
            or not all(isinstance(k, str) and k in facts for k in s["facts"])
        ):
            return [f"sentence {i}: malformed or cites an unknown fact"]
        cited += s["facts"]
        if not re.fullmatch(_pattern(facts[k] for k in s["facts"]), _plain(s["text"])):
            out.append(f"sentence {i}: says something else than its facts")
    if sorted(cited) != sorted(chosen(packet_, intent)):
        out.append("a fact is missing, repeated or off topic")
    return out


def falsify(sentences: list[dict], names: Sequence[str], rng: Random) -> dict[str, list[dict]]:
    """One wrong text per kind of mistake a language model could make."""

    def edit(i, text):
        return [{**s, "text": text} if j == i else s for j, s in enumerate(sentences)]

    out = {}
    first = sentences[0]["text"]
    for i, s in enumerate(sentences):
        text = s["text"]
        here = sorted({n for n in names if n in text}, key=len, reverse=True)
        if " không " in text:
            out.setdefault("negation dropped", edit(i, text.replace(" không ", " ", 1)))
            out.setdefault("negation split off", edit(i, text.replace(" không ", " không, ", 1)))
            out.setdefault("doubt added", edit(i, text.replace(" không ", " cho là không ", 1)))
        if m := re.search(r"\b\d+%", text):
            out.setdefault("probability raised", edit(i, text.replace(m[0], "100%", 1)))
        if m := re.search(r"ngày (\d+)", text):
            out.setdefault("day changed", edit(i, text.replace(m[0], f"ngày {int(m[1]) + 3}", 1)))
        if here:
            other = rng.choice([n for n in names if n not in text] or ["O_Lost"])
            out.setdefault("activity replaced", edit(i, text.replace(here[0], other)))
        if len(here) > 1 and here[1] not in here[0]:
            swapped = text.replace(here[0], "\0").replace(here[1], here[0]).replace("\0", here[1])
            out.setdefault("activities swapped", edit(i, swapped))
        for a, b in ((" trước ", " sau "), (" sau ", " trước ")):
            if a in text:
                out.setdefault("order reversed", edit(i, text.replace(a, b, 1)))
        if " đạt" in text and " không đạt" not in text:
            out.setdefault("verdict flipped", edit(i, text.replace(" đạt", " không đạt", 1)))
    code = re.search(r"\bR\d\d\b", first)
    if code:
        out["rule replaced"] = edit(0, first.replace(code[0], "R01" if code[0] != "R01" else "R02"))
    out["certainty added"] = edit(0, "Chắc chắn " + first)
    out["legal claim added"] = edit(0, first + " Đây là vi phạm pháp luật.")
    out["hidden event claimed"] = edit(0, first + f" {rng.choice(list(names))} đã xảy ra.")
    out["person named"] = edit(0, first + " Người làm là User_12.")
    out["turned into a question"] = edit(0, first.rstrip(".") + "?")
    if len(sentences) > 1:
        out["caveat dropped"] = sentences[:-1]
        out["wrong citation"] = [{**sentences[0], "facts": sentences[1]["facts"]}, *sentences[1:]]
        a, b, *rest = sentences
        linked = f"{a['text'].rstrip('.')} vì {b['text']}"
        out["cause invented"] = [{"facts": [*a["facts"], *b["facts"]], "text": linked}, *rest]
    return out


def reword(sentences: list[dict], rng: Random) -> list[dict]:
    """A harmless rewording: connectors in front, and the first two facts joined."""

    def opened(text):
        phrase = rng.choice(("", *CONNECTORS))
        return f"{phrase.capitalize()}, {text}" if phrase else text

    out = [{**s, "text": opened(s["text"])} for s in sentences]
    if len(out) > 1:
        a, b, *rest = sentences
        text = opened(f"{a['text'].rstrip('.')}{rng.choice((', ', '; ', ' và ', ', và '))}{b['text']}")
        out = [{"facts": [*a["facts"], *b["facts"]], "text": text}, *out[2:]]
    return out
