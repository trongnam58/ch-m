"""Checks of a drafted norm against the words of the law. No model takes part."""

import re

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}
DURATION = re.compile(
    rf"\b(\d+|{'|'.join(WORDS)})\s+(?:calendar |working )?(hour|day|week|month|year)s?\b", re.IGNORECASE
)
BEFORE = re.compile(r"\b(?:before|prior to)\b", re.IGNORECASE)
START = re.compile(r"\bfrom the day\b", re.IGNORECASE)
RIGHT = re.compile(r"\bshall have a period\b|\bright\b|\bmay\b", re.IGNORECASE)
OPEN = re.compile(
    r"\b(?:in good time|sufficient|significant|adequate|immediately|without undue delay|"
    r"where (?:appropriate|necessary|applicable)|if applicable|as referred to in [^,;.]+)",
    re.IGNORECASE,
)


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
    quote, starts = norm["quote"], _after(START, norm["quote"])
    out = []
    if len(starts) != len(START.findall(text)):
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


def problems(norm: dict, text: str) -> list[str]:
    """Why this norm cannot be trusted as a copy of the law. Empty when it can."""
    quote = norm["quote"]
    if not quote.strip() or quote not in text:
        return ["quote: not an exact passage of the clause"]
    parts = [("earlier", e) for e in norm["earlier"]]
    parts += [(k, norm[k]) for k in ("later", "limit", "condition") if norm[k]]
    out = [f"{k}: '{p}' is not inside the quote" for k, p in parts if not _part_of(p, quote)]
    if sorted(durations(quote)) != sorted(durations(norm["limit"])):
        out.append("limit: must repeat every period named in the quote, and no other")
    if norm["modality"] == "right" and not RIGHT.search(quote):
        out.append("modality: the quote grants no right")
    if norm["modality"] == "obligation" and re.search(r"\bshall have a period\b", quote):
        out.append("modality: a period in which someone may act is a right, not an obligation")
    if norm["modality"] == "obligation" and not re.search(r"\b(?:shall|must)\b", quote):
        out.append("modality: the quote imposes no duty; include the words that do")
    if norm["kind"] == "content":
        return out
    if not norm["earlier"] or not norm["later"]:
        return [*out, "events: an order or a window needs earlier and later events"]
    if norm["kind"] == "window" and not norm["limit"]:
        out.append("limit: a window needs its period")
    return out or (_window(norm, text) if norm["kind"] == "window" else _order(norm))
