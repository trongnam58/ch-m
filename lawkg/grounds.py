"""Where in the clause each field of a drafted norm stands, and what a reader still has to settle.

`faults` are reasons to refuse a draft: the field has no ground in the clause. `doubts` are not. The law
often leaves the subject out, says "he", or uses the passive. Such a draft may be right, so it goes on to a
person with the open point named. Nothing here approves anything, and a draft in the right form is not a
true one.
"""

import re
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from . import lexicon

NAMED, ELSEWHERE, PRONOUN, UNSTATED, ABSENT = ("named", "elsewhere", "pronoun", "unstated", "absent")
HE = re.compile(r"\b(?:he|she|it|they)\b(?=(?:,[^,]*,)?\s+(?:shall|must|may|should)\b)", re.IGNORECASE)
MODAL = re.compile(
    r"\b(?:shall|must|should|may|is required to|are required to)\b(?P<no>\s+not\b)?", re.IGNORECASE
)
# "Member States shall ensure that ..." and the like put the norm on whoever is named after it.
STATES = (
    r"\bMember States shall (?:also |further )?(?:(?:ensure|require|provide) that\b|prohibit\b|"
    r"require(?= (?:the|an?|any|each) [\w ]{1,40}? to\b))"
)
THROUGH = re.compile(rf"{STATES}|\bshall\s+(?:ensure|require|provide)\s+that\b", re.IGNORECASE)
# Says what a provision covers or what follows from it, and tells nobody to act. Only when no party is
# the subject: "the creditor shall apply the rate" is a duty.
EFFECT = re.compile(
    r"\b(?:shall|must)\s+(?:not\s+)?(?:(?:also|only|likewise)\s+)?(?:apply(?=\s+(?:to|from|where|when|if|in|only|for)\b|[\s]*[.;,:]|\s*$)|"
    r"enter into force|(?:in any event )?expire\b|cease\b|terminate|be applicable|be without prejudice|form (?:an integral )?part|"
    r"prevail|take effect|have (?:no )?effect)",
    re.IGNORECASE,
)
# Lets somebody off, or gives them a claim. "Shall not be liable" forbids nothing.
FREED = re.compile(
    r"\b(?:shall|must)\s+(?:be entitled to|have the right to|not\s+be\s+(?:obliged|required|liable|bound)\b|"
    r"not\s+(?:incur|bear)\b)",
    re.IGNORECASE,
)
ASIDE = re.compile(
    r"\b(?:which|who|whom|where|when|if|whether|unless|while|because)\b[^,;.:]*$", re.IGNORECASE
)
TIMED = re.compile(r"\b(?:before|after|prior to|within|until|no later than|not later than)\b", re.IGNORECASE)
MARK = re.compile(r"\(\w{1,4}\)\s*$")
NEGATIVE = re.compile(r"\b(?:unlawful|prohibited)\b|\bno (?!later|less|more|fewer|longer)", re.IGNORECASE)
PASSIVE = re.compile(
    r"\b(?:shall|must|should)(?:,[^,]*,)?\s+(?:\w+ly\s+)?be\s+\w+(?:ed|en|t|d)\b", re.IGNORECASE
)


class Ground(NamedTuple):
    status: str
    start: int  # in the text of the clause; -1 when there is no such place
    end: int
    words: str


def _at(text: str, quote_at: int, words: str) -> Ground:
    at = text.find(words, quote_at) if words else -1
    return Ground(NAMED if at >= 0 else ABSENT, at, at + len(words) if at >= 0 else -1, words)


def bearer(norm: Mapping, text: str) -> Ground:
    """Where the clause names who must act, or how it points to them."""
    who, quote = norm["bearer"], norm["quote"]
    base = text.find(quote)
    if who == UNSTATED:
        return Ground(UNSTATED, -1, -1, "")
    party = re.compile(rf"(?<!\w){re.escape(who)}s?(?!\w)", re.IGNORECASE)
    if m := party.search(quote):
        return Ground(NAMED, base + m.start(), base + m.end(), m[0])
    if m := party.search(text):
        status = PRONOUN if HE.search(quote) else ELSEWHERE
        return Ground(status, m.start(), m.end(), m[0])
    return Ground(ABSENT, -1, -1, "")


def act(norm: Mapping) -> list[tuple[str, str]]:
    """(field, words) of what the norm orders, forbids or allows. The other events only date it."""
    if norm["kind"] == "order":
        return [("earlier", e) for e in norm["earlier"]]
    return [("later", norm["later"])] if norm["later"] else []


def governing(quote: str, phrase: str) -> re.Match | None:
    """The verb of duty an act stands under. For a point of a list it is the one before the list."""
    at = quote.find(phrase)
    if inside := MODAL.search(phrase):
        return MODAL.search(quote, at + inside.start())
    head = quote[:at]
    if MARK.search(head) and ":" in head:
        head = head[: head.rindex(":")]
    else:
        head = head[max(head.rfind(". "), head.rfind("; ")) + 1 :].rjust(at)
    found = list(MODAL.finditer(head))
    return found[-1] if found else None


def _polarity(norm: Mapping) -> list[str]:
    """A norm may differ from its opposite in one "not"."""
    out, quote = [], norm["quote"]
    for field, words in act(norm):
        m = governing(quote, words)
        if not m:
            continue
        forbidden = bool(m["no"]) or bool(re.match(r"not\b", words, re.IGNORECASE))
        around = bool(NEGATIVE.search(quote))
        if norm["modality"] == "obligation" and forbidden:
            out.append(f"modality: '{m[0]} ... {words[:40]}' forbids this act, so {field} is no duty")
        if norm["modality"] == "prohibition" and not forbidden and not around:
            out.append(f"modality: nothing forbids '{words[:40]}'; '{m[0]}' orders or allows it")
    return out


def actor(norm: Mapping, parties: Sequence[str]) -> str | None:
    """The party the quote itself makes the subject of the act. None in the passive or without one."""
    quote, names = (norm["quote"], sorted(set(parties) - {UNSTATED}, key=len, reverse=True))
    party = rf"(?P<who>{'|'.join(map(re.escape, names))})s?"
    for _, words in act(norm) or [("quote", quote)]:
        opens = re.match(
            rf"(?:the\s+|an?\s+)?{party}\s+(?!(?:shall|must|should)\s+be\b)", words, re.IGNORECASE
        )
        head = quote[: quote.find(words)]
        stands = re.search(rf"(?<!\w){party}(?:\s+\w+ly)?\s*$", head, re.IGNORECASE)
        m = governing(quote, words) or (None if act(norm) else MODAL.search(quote))
        before = quote[: m.start()] if m and not re.match(r"\s+be\b", quote[m.end() :]) else ""
        subject = re.search(rf"(?<!\w){party}(?:,[^,]*,)?\s*$", before, re.IGNORECASE)
        if found := opens or stands or subject:
            return next(n for n in names if n.lower() == found["who"].lower())
    return None


def faults(norm: Mapping, text: str, parties: Sequence[str]) -> list[str]:
    """Fields without a ground in the clause."""
    out = []
    if bearer(norm, text).status == ABSENT and (who := actor(norm, parties)):
        out.append(f"bearer: the clause never names a {norm['bearer']}, and here the {who} acts")
    if norm["kind"] == "content":
        return out
    quote = norm["quote"]
    for field, words in [*(("earlier", e) for e in norm["earlier"]), ("later", norm["later"])]:
        at = quote.find(words) if words else -1
        if at >= 0 and lexicon.event(words, quote[:at], tuple(parties)) is None:
            out.append(f"{field}: '{words}' names a thing, not something that happens; copy the verb too")
    return out + _polarity(norm)


def places(norm: Mapping, text: str) -> dict[str, dict]:
    """field -> its ground, for the form, the graph and whoever follows a result back to the law."""
    base = text.find(norm["quote"])
    out = {"quote": _at(text, 0, norm["quote"]), "bearer": bearer(norm, text)}
    fields = [(f"earlier {i}", e) for i, e in enumerate(norm["earlier"], 1)]
    fields += [(k, norm[k]) for k in ("later", "condition", "limit") if norm[k]]
    out |= {name: _at(text, base, words) for name, words in fields}
    for field, words in act(norm):
        if m := governing(norm["quote"], words):
            out[f"modality of {field}"] = Ground(NAMED, base + m.start(), base + m.end(), m[0])
        if rest := _object(words):
            out[f"object of {field}"] = _at(text, base, rest)
    return {name: g._asdict() for name, g in out.items()}


def _object(words: str) -> str:
    """What the act is done to or about: the words after its verb."""
    parts = words.split()
    i = next((i for i, w in enumerate(parts) if lexicon.is_verb(w.strip(",;"))), None)
    return "" if i is None else " ".join(parts[i + 1 :])


def _subject(norm: Mapping) -> bool:
    """Does the party named as bearer stand where the one who acts stands?"""
    who, quote = norm["bearer"], norm["quote"]
    ensure = THROUGH.search(quote)
    if ensure and not who.startswith("Member State"):
        body = quote[ensure.end() :]
        opens = rf"(?:(?:where|if|when|before|after|in)\b[^,]*,\s*)?(?:the|an?|any|each|all)?\s*{re.escape(who)}s?\b"
        return (
            bool(re.match(rf"\s*{opens}", body, re.IGNORECASE)) or actor(norm | {"quote": body}, [who]) == who
        )
    return actor(norm, [who]) == who


def main_verb(quote: str) -> re.Match | None:
    """The first verb of duty or permission of the main clause: after "Member States shall ensure that"
    when there is one, and not inside "which the creditor may provide" or "where the rate may change"."""
    ensure = THROUGH.search(quote)
    start = ensure.end() if ensure else 0

    def beside(m: re.Match) -> bool:  # a side clause has one verb; the next one is the main clause's again
        side = ASIDE.search(quote, start, m.start())
        return bool(side) and not MODAL.search(quote, side.start(), m.start())

    found = [m for m in MODAL.finditer(quote, start) if not beside(m)]
    return found[0] if found else MODAL.search(quote)


def main_modality(quote: str) -> str | None:
    """What the first verb of duty or permission of the quote says."""
    m = main_verb(quote)
    if not m:
        return None
    if EFFECT.match(quote, m.start()):
        return "deeming"
    if FREED.match(quote, m.start()) or m[0].lower().startswith("may") and not m["no"]:
        return "right"
    return "prohibition" if m["no"] or re.match(r"\s+prohibit\b", quote[m.end() :]) else "obligation"


def doubts(norm: Mapping, text: str, rest: Sequence[str]) -> list[str]:
    """Points a person has to settle, in the words of the form. `rest`: limiting words left out."""
    who, found, out = norm["bearer"], bearer(norm, text), []
    if found.status == ABSENT:
        out.append(f"Cả khoản không nhắc tới {who}. Máy tự suy ra, cần căn cứ ở điều khác.")
    if found.status == ELSEWHERE:
        out.append(f"Câu trích không nêu ai phải làm. Máy chọn {who} vì khoản này có nhắc ở chỗ khác.")
    if found.status == PRONOUN:
        out.append(f"Câu trích chỉ viết đại từ. Máy hiểu là {who}.")
    if found.status == UNSTATED:
        out.append("Khoản này không nói rõ ai phải làm.")
    if found.status == NAMED and PASSIVE.search(norm["quote"]) and norm["kind"] != "content":
        out.append(f"Câu bị động: xem {who} có đúng là bên phải làm không.")
    elif found.status == NAMED and not _subject(norm):
        out.append(
            f"Câu trích có nhắc {who} nhưng không đặt làm chủ ngữ của động từ nghĩa vụ. Xem ai phải làm."
        )
    said = main_modality(norm["quote"])
    acts = said == "deeming" and found.status == NAMED and _subject(norm)  # "the creditor shall apply ..."
    if said and said != norm["modality"] != "deeming" and not acts:
        out.append(
            f"Động từ đầu câu trích là loại {said}, bản nháp ghi {norm['modality']}. Xem lại loại quy phạm."
        )
    if norm["kind"] == "content" and (timed := TIMED.search(norm["quote"])):
        out.append(
            f"Câu trích có '{timed[0]}' nhưng bản nháp không ghi thứ tự hay thời hạn. Xem có bỏ sót không."
        )
    if rest:
        out.append("Chữ giới hạn chưa ghi thành điều kiện: " + "; ".join(rest))
    return out
