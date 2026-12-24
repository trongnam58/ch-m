"""Checks of a drafted norm against the words of the law. No model takes part."""

import re
from collections.abc import Sequence

from . import grounds

BEARERS = ("creditor", "credit intermediary", "consumer", "Member State", "unstated")
DEEMING = "deeming"
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}
DURATION = re.compile(
    rf"\b(\d+|{'|'.join(WORDS)})\s+(?:calendar |working )?(hour|day|week|month|year)s?\b", re.IGNORECASE
)
BEFORE = re.compile(r"\b(?:before|prior to)\b", re.IGNORECASE)
# "between one and seven days" contains only one DURATION match.
_LOWER = r"(?:\d+|[a-z-]+)(?:\s+(?:calendar |working )?(?:hours?|days?|weeks?|months?|years?))?"
BOUNDED = re.compile(
    rf"\b(?:between {_LOWER} and|from {_LOWER} to|at least|no earlier than|not earlier than|"
    rf"not before|not less than|(?<!no )(?<!not )more than)\s+{DURATION.pattern}",
    re.IGNORECASE,
)
# "no later than 30 days after the despatch", "within one month of receipt"
DUE = re.compile(
    rf"{DURATION.pattern}\s+(?:after|of|from|following|as (?:from|of)|starting (?:from|on)|beginning on)\b",
    re.IGNORECASE,
)
BACKWARDS = re.compile(rf"{DURATION.pattern}\s+(?:before|prior to)\b", re.IGNORECASE)
LATEST = re.compile(r"\bwhichever\b|\bif (?:that|this) (?:day|date|event) is later\b", re.IGNORECASE)
FILLER = re.compile(
    r"\s*(?:the\s+)?(?:(?:day|date|moment|time)\s+(?:of|on which|when)\s+)?(?:the\s+)?", re.IGNORECASE
)
START = re.compile(r"\bfrom the day\b", re.IGNORECASE)
RIGHT = re.compile(r"\bshall have a period\b|\bright\b|\bmay\b", re.IGNORECASE)
OPEN = re.compile(
    r"\b(?:in good time|sufficient|significant|adequate|immediately|without undue delay|"
    r"where (?:appropriate|necessary|applicable)|if applicable|as referred to in [^,;.]+)",
    re.IGNORECASE,
)

DUTY = re.compile(r"\b(?:shall|must|should|is required to|are required to)\b", re.IGNORECASE)
POWER = re.compile(r"\bmay\b", re.IGNORECASE)
ENSURE = re.compile(grounds.STATES + r",?\s*")
DEEMED = re.compile(
    r"\bshall (?:not )?be (?:deemed|considered|regarded|treated as|understood)\b", re.IGNORECASE
)
BANNED = re.compile(
    r"\b(?:shall|must|may) not\b(?! (?:apply|affect|prejudice|incur|bear|be (?:obliged|required|liable|bound))\b)|\bunlawful\b|\bprohibited\b|\bshall (?:also )?prohibit\b|\bno (?!later|less|more|fewer|longer)(?:[\w-]+ ){1,6}(?:shall|may|must)\b",
    re.IGNORECASE,
)
LIMIT = (
    r"(?:where|when|if|unless|except|while|upon|subject to|provided that|notwithstanding|"
    r"in the case of|in the event|in accordance with|as a condition of)\b"
)
OPENS = re.compile(LIMIT, re.IGNORECASE)  # the condition of a whole sentence
LIMITS = re.compile(rf"\b{LIMIT}", re.IGNORECASE)  # a condition anywhere, perhaps of one part only
AGREEMENTS = re.compile(r"\bagreements? as referred to in Article\b")
# A party named right after one of these is mentioned, it is not the subject.
INSIDE = re.compile(
    r"\b(?:by|to|of|for|with|from|in|on|upon|under|than|if|where|when|whether|before|after|that|which|as|at)"
    r"\s+(?:(?:the|an?|any|each|every|such)\s+)*$",
    re.IGNORECASE,
)
SENTENCE = re.compile(r"(?<=[.;—])\s+(?:(?:\d+(?:\.\d+)*\.?|\(\w{1,4}\))\s+)*(?=[A-Z(])")
TOLD = (
    r"\s+(?:shall|must)(?:,[^,]*,)?\s+(?:\w+\s+)?be\s+(?:\w+\s+){0,2}"
    r"(?:informed|notified|advised|told|given|offered|sent|supplied|provided with)\b"
)


def speaks_of_order(quote: str) -> bool:
    """Words of order or of the start of a period, next to a duty."""
    return bool(START.search(quote) or (BEFORE.search(quote) and DUTY.search(quote)))


def durations(text: str) -> list[tuple[int, str]]:
    found = DURATION.findall(text)
    return [(WORDS.get(n.lower()) or int(n), unit.lower()) for n, unit in found]


def open_words(text: str) -> list[str]:
    """Words that need a judgement no event log can give."""
    return list(dict.fromkeys(OPEN.findall(text)))


def missed(text: str, norms: list[dict]) -> list[str]:
    """Sentences that oblige or permit something and that no accepted norm quotes."""
    out = []
    for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", text):
        covered = any(not n["problems"] and (n["quote"] in sentence or sentence in n["quote"]) for n in norms)
        spans = any(not n["problems"] and sentence[:40] in n["quote"] for n in norms)
        if re.search(r"\b(?:shall|must|may)\b", sentence) and not covered and not spans:
            out.append(sentence)
    return out


def _after(cue: re.Pattern, quote: str) -> list[tuple[int, int]]:
    """From each cue word to the next pause."""
    out = []
    for m in cue.finditer(quote):
        pause = re.search(r"[,;.]", quote[m.end() :])
        out.append((m.end(), m.end() + pause.start() if pause else len(quote)))
    return out


def _lies(phrase: str, spans: list[tuple[int, int]], quote: str) -> bool:
    """Most of the phrase is inside one of the spans."""
    places = [m.start() for m in re.finditer(re.escape(phrase), quote)]
    return any(2 * (min(i + len(phrase), b) - max(i, a)) > len(phrase) for i in places for a, b in spans)


def _window(norm: dict, text: str) -> list[str]:
    """A right runs "from the day ...", a duty or a ban "within 30 days of ..."."""
    return _allowed(norm, text) if norm["modality"] == "right" else _due(norm)


def _due(norm: dict) -> list[str]:
    quote = norm["quote"]
    if BACKWARDS.search(quote):
        return []  # copied well perhaps, and counted from a later event: capability.py refuses it
    starts = _after(DUE, quote)
    if not starts:
        return ["earlier: the quote names no event the period runs from; use kind content"]
    out = []
    if len(starts) != len(norm["earlier"]) or LATEST.search(quote):
        out.append("earlier: name every event from which the period may run, and no other")
    out += [f"direction: no period runs from '{e}'" for e in norm["earlier"] if not _opens(e, starts, quote)]
    if _lies(norm["later"], starts, quote):
        out.append("direction: the period starts with this event; later must be what is due in it")
    return out


def _opens(phrase: str, spans: Sequence[tuple[int, int]], quote: str) -> bool:
    """The phrase stands right behind the words that start the period."""
    return any(FILLER.fullmatch(quote[a : max(a, quote.find(phrase, a))]) for a, _ in spans)


def _allowed(norm: dict, text: str) -> list[str]:
    quote = norm["quote"]
    said = _after(START, quote)
    starts, out = (said or _after(DUE, quote), [])  # "from the day of", or else "within 14 days of"
    if not starts:
        out.append("earlier: the quote names no day the period runs from; use kind content")
    if len(said) != len(START.findall(text)):
        out.append("earlier: the quote must reach every 'from the day' of the clause")
    if not all(any(_lies(e, [s], quote) for e in norm["earlier"]) for s in starts):
        out.append("earlier: name every day from which the period may run")
    out += [f"direction: no period runs from '{e}'" for e in norm["earlier"] if not _lies(e, starts, quote)]
    if not re.search(rf"\b(?:in which|may|right)\s+(?:to\s+)?{re.escape(norm['later'])}", quote):
        out.append("later: must be the act the law permits, starting with its verb")
    return out


def _order(norm: dict) -> list[str]:
    quote, spans = norm["quote"], _after(BEFORE, norm["quote"])
    out = [
        f"direction: the law puts '{e}' after the word 'before', so it is the later event"
        for e in norm["earlier"]
        if _lies(e, spans, quote)
    ]
    if not _lies(norm["later"], spans, quote):
        out.append("direction: the later event must be the one the law names after the word 'before'")
    return out


def _part_of(part: str, quote: str) -> bool:
    """Whole words only."""
    return bool(part.strip()) and bool(re.search(rf"(?<!\w){re.escape(part)}(?!\w)", quote))


def _covered(at: int, whole: str, conditions: Sequence[str]) -> bool:
    return any(m.start() <= at < m.end() for c in conditions if c for m in re.finditer(re.escape(c), whole))


def sentence(quote: str, text: str) -> tuple[str, int]:
    """(from the start of the sentence the quote begins in to the end of the quote, where the quote starts)"""
    at = text.find(quote)
    start = max([m.end() for m in SENTENCE.finditer(text, 0, at + 1) if m.end() <= at], default=0)
    return text[start : at + len(quote)], at - start


def lost_condition(quote: str, conditions: Sequence[str], text: str) -> list[str]:
    """Conditions of the whole sentence that were not copied, even if the quote starts after them."""
    whole, _ = sentence(quote, text)
    ensure = ENSURE.match(whole)
    body = ensure.end() if ensure else 0
    duty = DUTY.search(whole, body)
    opening = [m for m in [OPENS.match(whole, body)] if m]
    opening += AGREEMENTS.finditer(whole, body, duty.start() if duty else len(whole))
    return [
        re.split(r"[;.]|,(?! \()", whole[m.start() :])[0].strip()
        for m in opening
        if not _covered(m.start(), whole, conditions)
    ]


def limits(quote: str, conditions: Sequence[str]) -> list[str]:
    """Other limiting words in the quote. They may bind one part only, so a person has to look."""
    return [
        re.split(r"[,;.]", quote[m.start() :])[0].strip()
        for m in LIMITS.finditer(quote)
        if not _covered(m.start(), quote, conditions)
    ]


def names(who: str, quote: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(who)}s?(?!\w)", quote, re.IGNORECASE))


def _acts(who: str, others: Sequence[str], head: str, tail: str) -> bool:
    """`head` and `tail` stand before and after the verb. True also when nobody is its subject."""

    def subject(party: str) -> bool:
        found = re.finditer(rf"(?<!\w){re.escape(party)}s?(?!\w)", head, re.IGNORECASE)
        return any(not INSIDE.search(head[: m.start()]) for m in found)

    passive = r"(?:,[^,]*,)?\s+(?:\w+\s+)?be\b.*\bby\s+(?:\w+\s+)?|.{0,30}\bunlawful (?:for )?"
    agent = re.match(rf"(?:{passive}){re.escape(who)}(?!\w)", tail, re.IGNORECASE)
    return bool(agent) or subject(who) or not any(map(subject, others))


def wrong_bearer(who: str, quote: str, others: Sequence[str] = ()) -> str | None:
    """Why the named party is not the one who acts. None also when the quote names nobody who does."""
    ensure = ENSURE.search(quote)
    if ensure and who in ("Member State", "Member States"):
        return "bearer: Member States only ensure it; name who must act"
    if not names(who, quote):
        return None
    if re.search(rf"\b{re.escape(who)}{TOLD}", quote, re.IGNORECASE):
        return f"bearer: {who} receives here; name who must act, or unstated if the clause does not say"
    body = quote[ensure.end() :] if ensure else quote
    verb = DUTY.search(body) or POWER.search(body)
    if verb:
        acts = _acts(who, others, body[: verb.start()], body[verb.end() :])
        return None if acts else f"bearer: {who} is not the one the duty is put on"
    # "ensure that the creditor assesses the consumer's ..." has no verb of duty: the first one named acts.
    main = re.sub(r"^(?:(?:before|after|" + LIMIT + r")[^,]*,\s*)+", "", body, flags=re.IGNORECASE)
    at = main.lower().find
    earlier = [o for o in others if names(o, main) and at(o.lower()) < at(who.lower())]
    return f"bearer: {who} is not the one the duty is put on" if names(who, main) and earlier else None


def wrong_modality(modality: str, quote: str) -> list[str]:
    first, banned = DUTY.search(quote), bool(BANNED.search(quote))
    deemed = bool(first and DEEMED.match(quote, first.start()))
    out = []
    if deemed != (modality == DEEMING) and not (modality == DEEMING and grounds.EFFECT.search(quote)):
        out.append(
            "modality: 'shall be deemed' and the like say what counts as done; use deeming for them only"
        )
    if modality == "right" and not (RIGHT.search(quote) or grounds.FREED.search(quote)):
        out.append("modality: the quote grants no right")
    if modality == "prohibition" and not banned:
        out.append("modality: the quote forbids nothing")
    if modality != "obligation":
        return out
    if banned and not DUTY.search(BANNED.sub("", quote)):
        out.append("modality: the quote forbids, so it is a prohibition")
    if re.search(r"\bshall have a period\b", quote):
        out.append("modality: a period in which someone may act is a right, not an obligation")
    if not DUTY.search(quote) and not banned:
        out.append("modality: the quote imposes no duty; include the words that do")
    return out


def problems(norm: dict, text: str, parties: Sequence[str] = BEARERS) -> list[str]:
    """Why this norm cannot be trusted as a copy of the law. Empty when it can."""
    quote = norm["quote"]
    if not quote.strip() or quote not in text:
        return ["quote: not an exact passage of the clause"]
    parts = [("earlier", e) for e in norm["earlier"]]
    parts += [(k, norm[k]) for k in ("later", "limit", "condition") if norm[k]]
    out = [f"{k}: '{p}' is not inside the quote" for k, p in parts if not _part_of(p, quote)]
    if sorted(durations(quote)) != sorted(durations(norm["limit"])):
        out.append("limit: must repeat every period named in the quote, and no other")
    if any(m[0] not in norm["limit"] for m in BOUNDED.finditer(quote)):
        out.append("limit: copy the lower bound as well as the duration")
    out += wrong_modality(norm["modality"], quote)
    lost = lost_condition(quote, [norm["condition"]], text)
    out += [
        f"condition: '{c}' limits the whole norm; copy it, and start the quote no later than it" for c in lost
    ]
    if fault := wrong_bearer(norm["bearer"], quote, parties):
        out.append(fault)
    out += grounds.faults(norm, text, parties)
    if norm["kind"] == "content":
        return out
    if not norm["earlier"] or not norm["later"]:
        out.append("events: an order or a window needs earlier and later events")
    if norm["kind"] == "window" and not norm["limit"]:
        out.append("limit: a window needs its period")
    return out + (_window(norm, text) if norm["kind"] == "window" else _order(norm))
