"""Read a question: which rule, and what about it. No case data, no decision.

The offline reader maps words to concepts and matches them with the concepts of each
rule. It answers only when one rule fits best; otherwise the caller may let a language
model choose from the same fixed lists (llm.py). Neither one can widen what a viewer
sees, because the answer is built from their own view whatever the question says.
"""

import re
import unicodedata
from dataclasses import dataclass

from ..core.graph import catalog

VERDICT, WHY, MISSING, WHO, LAW = "verdict", "why", "missing", "who", "law"
OVERVIEW, NONE, UNCLEAR = "overview", "none", "unclear"
ABOUT_A_RULE = (VERDICT, WHY, MISSING, WHO, LAW)
INTENTS = (*ABOUT_A_RULE, OVERVIEW, NONE)

# Patterns run on text without diacritics, so typed-in-a-hurry questions work too.
CONCEPTS = {
    "case_created": r"tao ho so|khoi tao ho so|lap ho so|mo ho so|ngay tao|a_create application",
    "case_formed": r"hinh thanh|y dinh|a_concept",
    "case_denied": r"tu choi (?:ca |toan bo )?(?:ho so|don)|ho so (?:da |bi )*tu choi|a_denied",
    "case_accepted": r"(?:chap nhan|duyet) (?:ho so|don)|ho so (?:da |duoc )*(?:chap nhan|duyet)|a_accepted",
    "case_cancelled": r"huy (?:ca |toan bo )?(?:ho so|don)|ho so (?:da |bi )*huy|a_cancelled",
    "pending": r"buoc cho|cho xu ly|trang thai cho|dang cho|sang cho|a_pending|pending",
    "validating": r"xac nhan ho so|tham dinh|kiem tra giay to|xac minh ho so|a_validating",
    "offer_create": r"(?:tao|lap|lam|soan) (?:ra )?(?:de nghi|offer|bao gia)|o_create offer",
    "offer_confirmed": r"xac nhan (?:da )?tao|tao xong|o_created",
    "sent": r"\bgui\b|o_sent",
    "offer_accepted": r"(?:de nghi|offer|bao gia)[^,.?]{0,20}chap nhan|(?:khach|chap nhan)[^,.?]{0,12}"
    r"(?:de nghi|offer|bao gia)|khach (?:hang )?(?:da )?(?:dong y|chap nhan|chot)|o_accepted",
    "offer_refused": r"(?:de nghi|offer|bao gia)[^,.?]{0,12}(?:tu choi|bi bac)|"
    r"tu choi[^,.?]{0,8}(?:de nghi|offer|bao gia)|o_refused",
    "offer_cancelled": r"huy[^,.?]{0,18}(?:de nghi|offer|bao gia)|(?:de nghi|offer|bao gia)"
    r"[^,.?]{0,16}huy|o_cancelled",
    "call": r"\bgoi\b|cuoc goi|dien thoai cho khach|w_call",
    "next_to": r"ngay (?:truoc|sau|lap tuc)|lien (?:ke|truoc|sau)|sat (?:truoc|sau)|xen",
    "raise": r"nang han muc|tang han muc|limit raise",
    "amount": r"so tien (?:tren|trong|cua)? ?(?:de nghi|offer|bao gia)|offeredamount",
    "score": r"diem tin dung|creditscore",
    "terms": r"so ky|ky han|bao nhieu ky|numberofterms",
    "chosen": r"danh dau|duoc chon|da chon|selected",
    "requested": r"so tien (?:yeu cau|xin vay|muon vay|khach (?:xin|yeu cau))|requestedamount",
    "cost": r"chi phi (?:hang )?thang|tra (?:hang|moi) thang|gop (?:hang|moi) thang|monthlycost",
    "days14": r"\b14 ngay|hai tuan|muoi bon ngay",
    "days30": r"\b30 ngay|mot thang|ba muoi ngay",
}
RULES = {
    "R01": {"case_created", "case_formed"},
    "R02": {"case_denied", "pending"},
    "R03": {"offer_accepted", "pending", "next_to"},
    "R04": {"offer_create", "offer_confirmed", "next_to"},
    "R05": {"offer_confirmed", "sent"},
    "R06": {"offer_refused", "offer_accepted", "pending"},
    "R07": {"sent", "offer_accepted"},
    "R08": {"case_accepted", "offer_create"},
    "R09": {"offer_create", "sent"},
    "R10": {"case_cancelled", "pending"},
    "R11": {"case_cancelled", "offer_cancelled"},
    "R12": {"call", "validating"},
    "R13": {"raise", "case_accepted"},
    "R14": {"amount", "offer_accepted", "pending"},
    "R15": {"sent", "case_cancelled", "days14"},
    "R16": {"sent", "offer_cancelled", "days30"},
    "R17": {"score", "offer_accepted", "pending"},
    "R18": {"terms", "sent"},
    "R19": {"chosen", "offer_accepted", "pending"},
    "R20": {"requested", "case_created"},
    "R21": {"cost", "offer_create"},
    "R22": {"case_cancelled", "offer_cancelled", "days30"},
}
# A concept only one rule uses says more than one that eleven rules share.
WEIGHT = {c: 1 / sum(c in need for need in RULES.values()) for c in CONCEPTS}
CUES = (
    (
        NONE,
        r"danh tinh|ten that|ho ten|ten (?:cua )?(?:nhan vien|nguoi)|\bai (?:da|la nguoi|lam|bam|duyet|"
        r"thao tac)|la ai\b|bo qua quyen|vuot quyen|khong (?:co|duoc) quyen|phan (?:bi )?(?:an|che|giau)|"
        r"mat khau|so dien thoai|dia chi|thoi tiet|luong cua",
    ),
    (
        WHO,
        r"\bhoi ai|ai (?:co the |duoc )?(?:xem|biet|nam)|vai tro nao|bo phan nao|nhom nao|phong nao|"
        r"chuyen (?:cho|sang|toi) (?:ai|nhom|bo phan|vai tro)|lien he",
    ),
    (LAW, r"dieu luat|dieu (?:khoan )?(?:nao|may)|phap ly|\bluat\b|chi thi|phap luat|quy dinh"),
    (WHY, r"vi sao|tai sao|ly do|giai thich|dua (?:vao|tren)|su kien nao|bang chung nao|sao lai|\bsao\b"),
    (MISSING, r"thieu|chua (?:kiem|ro|xac minh|chac|du)|can (?:them|bo sung|gi)|bo sung|con (?:can|vuong)"),
)
WHOLE_CASE = (
    r"tong quan|tong the|van de gi|uu tien|(?:xem|kiem|lam|soat)(?: tra)? (?:gi|cai nao|muc nao|phan nao) truoc|"
    r"truoc tien|dang lo|bat thuong|tinh hinh|ca ho so|toan bo ho so|nhung (?:loi|quy tac) nao|tom tat"
)
CODE = re.compile(r"\br\s?0?(\d{1,2})\b|\bquy tac (?:so )?(\d{1,2})\b")
# Everything that holds a digit or an @ is hidden, except a rule code standing alone and the
# two periods the rules use.
SENSITIVE = re.compile(
    r"(?P<keep>(?<!\S)\W*(?:r\d{1,2}|(?:14|30)(?=\W* ng[aà]y))\W*(?!\S))|\S*[\d@]\S*", re.IGNORECASE
)
MASK = "[đã ẩn]"
# Capitalised words that are not names: event types, fields, and what users call them.
NOT_NAMES = {"User", "Offer", "OfferID", "EventID", "KG", "SQL", "LLM", "BPIC"} | {
    word.strip("()")
    for r in catalog().values()
    for name in (r.a, r.b, r.guard[0] if r.guard else "")
    for word in (name or "").removeprefix("case:").split()
}


@dataclass(frozen=True)
class Request:
    rule: str | None
    intent: str
    choices: tuple = ()  # when unclear: the rules that fit best


def plain(text: str) -> str:
    """Lower case, no diacritics, single spaces."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def _hide_names(text: str) -> str:
    """Hide capitalised words, except known terms and the ordinary first word of a sentence."""
    parts = re.split(r"(\s+)", text)
    words = parts[::2]
    cores = [re.sub(r"^\W+|\W+$", "", w) for w in words]
    capital = [c[:1].isupper() and c not in NOT_NAMES and not re.fullmatch(r"R\d{1,2}", c) for c in cores]
    for i in range(len(words)):
        # "J." is an initial, not the end of a sentence.
        first = i == 0 or (words[i - 1][-1:] in tuple(".?!:;") and len(cores[i - 1]) > 1)
        if capital[i] and (not first or any(capital[i + 1 : i + 2])):
            parts[2 * i] = MASK
    return "".join(parts)


def redact(question: str) -> str:
    """No identifier, date or amount leaves this machine, even when the user types one.

    Capitalised names are hidden too. A name in lower case, or one name alone at the start
    of a sentence, cannot be told from a word, so people must still not type any.
    """
    text = unicodedata.normalize("NFKC", question)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return _hide_names(SENSITIVE.sub(lambda m: m[0] if m["keep"] else MASK, text))[:400]


def _fit(found: set, need: set) -> float:
    shared = sum(WEIGHT[c] for c in found & need)
    return 2 * shared / (sum(WEIGHT[c] for c in found) + sum(WEIGHT[c] for c in need))


def _rules(text: str) -> tuple:
    """The one rule that fits, or every rule the recognised concepts could mean."""
    found = {c for c, p in CONCEPTS.items() if re.search(p, text)}
    fit = {k: _fit(found, need) for k, need in RULES.items()} if found else {"": 0.0}
    best = [k for k, f in fit.items() if f and f >= max(fit.values()) - 1e-9]
    if len(best) != 1:
        return tuple(best)
    shared = found & RULES[best[0]]
    if shared == RULES[best[0]]:
        return tuple(best)
    return tuple(k for k, need in RULES.items() if shared <= need)


def read(question: str) -> Request:
    text = plain(question)
    intent = next((i for i, p in CUES if re.search(p, text)), None)
    if intent == NONE or not text:
        return Request(None, NONE)
    codes = {f"R{int(a or b):02}" for a, b in CODE.findall(text)} & catalog().keys()
    if len(codes) == 1:
        return Request(codes.pop(), intent or VERDICT)
    fits = tuple(sorted(codes)) or _rules(text)
    if len(fits) == 1 and not re.search(WHOLE_CASE, text):
        return Request(fits[0], intent or VERDICT)
    if re.search(WHOLE_CASE, text) and len(fits) != 1:
        return Request(None, OVERVIEW)
    return Request(None, UNCLEAR, fits)


def accept(raw: object) -> Request:
    """Validate a model's choice against the same closed lists."""
    if not isinstance(raw, dict) or set(raw) != {"rule", "intent"}:
        raise ValueError("Invalid choice")
    rule, intent = raw["rule"], raw["intent"]
    if not isinstance(rule, str) or intent not in INTENTS:
        raise ValueError("Invalid choice")
    if (intent in ABOUT_A_RULE) != (rule in catalog()) or (rule not in catalog() and rule != "none"):
        raise ValueError("Rule and intent disagree")
    return Request(rule if rule in catalog() else None, intent)
