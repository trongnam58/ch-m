"""Small closed word lists: does a phrase name something that happens, or only a thing?

The place of a word decides first: what stands after "shall" or "to" is a verb, whatever the lists say.
The lists only settle what the place leaves open. A word they do not hold is not an event, so a draft may
be refused that a longer list would accept. That error costs one more look, the other one a wrong rule.
"""

import re

VERBS = frozenset(
    [
        "accept",
        "acknowledge",
        "act",
        "adapt",
        "agree",
        "allow",
        "amend",
        "announce",
        "apply",
        "approve",
        "arrange",
        "ask",
        "assess",
        "assign",
        "assist",
        "authorise",
        "bear",
        "become",
        "begin",
        "bind",
        "bring",
        "calculate",
        "cancel",
        "carry",
        "change",
        "check",
        "choose",
        "claim",
        "collect",
        "communicate",
        "compare",
        "complete",
        "comply",
        "conclude",
        "confirm",
        "consent",
        "consult",
        "contact",
        "continue",
        "cooperate",
        "correct",
        "create",
        "decide",
        "declare",
        "deliver",
        "demand",
        "demonstrate",
        "deny",
        "designate",
        "determine",
        "disclose",
        "discharge",
        "dispatch",
        "display",
        "draw",
        "effect",
        "enable",
        "end",
        "ensure",
        "enter",
        "establish",
        "evaluate",
        "examine",
        "execute",
        "exercise",
        "expire",
        "explain",
        "extend",
        "file",
        "find",
        "fulfil",
        "give",
        "grant",
        "handle",
        "hold",
        "identify",
        "implement",
        "impose",
        "inform",
        "initiate",
        "issue",
        "keep",
        "know",
        "lapse",
        "make",
        "maintain",
        "meet",
        "monitor",
        "notify",
        "obtain",
        "offer",
        "open",
        "pay",
        "perform",
        "permit",
        "place",
        "prepare",
        "present",
        "prevent",
        "process",
        "proceed",
        "promote",
        "propose",
        "prove",
        "provide",
        "publish",
        "purchase",
        "reach",
        "receive",
        "record",
        "recover",
        "refuse",
        "refund",
        "register",
        "reject",
        "reimburse",
        "remind",
        "renew",
        "repay",
        "replace",
        "report",
        "request",
        "require",
        "respond",
        "restrict",
        "retain",
        "return",
        "review",
        "revise",
        "revoke",
        "sell",
        "send",
        "set",
        "settle",
        "sign",
        "specify",
        "start",
        "state",
        "stop",
        "submit",
        "supply",
        "suspend",
        "take",
        "tell",
        "terminate",
        "transfer",
        "transmit",
        "treat",
        "update",
        "use",
        "verify",
        "warn",
        "withdraw",
        "withhold",
        "write",
    ]
)
IRREGULAR = frozenset(
    [
        "became",
        "begun",
        "bore",
        "borne",
        "bought",
        "bound",
        "brought",
        "chose",
        "chosen",
        "drawn",
        "drew",
        "entered",
        "found",
        "gave",
        "given",
        "held",
        "kept",
        "knew",
        "known",
        "made",
        "met",
        "paid",
        "said",
        "sent",
        "sold",
        "stated",
        "took",
        "taken",
        "told",
        "withdrawn",
        "withdrew",
        "withheld",
        "written",
        "wrote",
    ]
)
# Verbs that are at least as often names of things. They need a place that makes them verbs.
AS_THINGS = frozenset(
    [
        "act",
        "change",
        "claim",
        "contact",
        "demand",
        "display",
        "end",
        "file",
        "form",
        "grant",
        "offer",
        "place",
        "present",
        "process",
        "purchase",
        "record",
        "refund",
        "register",
        "report",
        "request",
        "review",
        "set",
        "start",
        "state",
        "supply",
        "transfer",
        "use",
    ]
)
EVENTS = frozenset(
    [
        "acceptance",
        "acquisition",
        "activation",
        "adjustment",
        "adoption",
        "amendment",
        "announcement",
        "application",
        "approval",
        "assessment",
        "assignment",
        "award",
        "calculation",
        "cancellation",
        "change",
        "commencement",
        "communication",
        "completion",
        "conclusion",
        "confirmation",
        "consent",
        "consultation",
        "decision",
        "decrease",
        "default",
        "delivery",
        "despatch",
        "disbursement",
        "disclosure",
        "dispatch",
        "dissolution",
        "drawdown",
        "entry",
        "establishment",
        "evaluation",
        "examination",
        "execution",
        "exercise",
        "expiry",
        "expiration",
        "extension",
        "failure",
        "filing",
        "fulfilment",
        "grant",
        "granting",
        "implementation",
        "increase",
        "issuance",
        "issue",
        "lapse",
        "loss",
        "modification",
        "notice",
        "notification",
        "occurrence",
        "opening",
        "payment",
        "performance",
        "provision",
        "publication",
        "purchase",
        "receipt",
        "reduction",
        "refusal",
        "registration",
        "rejection",
        "reimbursement",
        "release",
        "renewal",
        "repayment",
        "replacement",
        "request",
        "response",
        "return",
        "review",
        "revision",
        "revocation",
        "sale",
        "sending",
        "signature",
        "signing",
        "submission",
        "supply",
        "suspension",
        "termination",
        "transfer",
        "transmission",
        "update",
        "use",
        "variation",
        "verification",
        "withdrawal",
    ]
)
MOMENTS = frozenset(
    ["day", "days", "date", "dates", "moment", "time", "end", "beginning", "start", "expiry", "instant"]
)
AUXILIARY = re.compile(r"\b(?:is|are|was|were|be|been|being|has|have|had|does|do)\b", re.IGNORECASE)
SMALL = frozenset(
    [
        "the",
        "a",
        "an",
        "any",
        "each",
        "every",
        "such",
        "his",
        "her",
        "its",
        "their",
        "this",
        "that",
        "these",
        "those",
        "no",
        "all",
        "both",
        "other",
        "of",
    ]
)
MODAL = re.compile(
    r"(?:\b(?:shall|must|may|should|will|can|cannot|not|to)|:\s*\(\w{1,4}\)|[;,]\s*(?:and\s+|or\s+)?\(\w{1,4}\))"
    r"(?:,[^,]*,)?(?:\s+\w+ly)?\s*$",
    re.IGNORECASE,
)


def _bases(word: str) -> set[str]:
    """What a verb form may come from: assesses, assessed, assessing, notified, submitting."""
    out = {word}
    for end, more in (("s", ("",)), ("es", ("",)), ("ed", ("", "e")), ("ing", ("", "e"))):
        if word.endswith(end) and len(word) > len(end) + 1:
            stem = word[: -len(end)]
            out |= {stem + m for m in more}
            if len(stem) > 2 and stem[-1] == stem[-2]:
                out.add(stem[:-1])
    if word.endswith(("ies", "ied")):
        out.add(word[:-3] + "y")
    return out


def is_verb(word: str) -> bool:
    word = word.lower()
    return word in IRREGULAR or bool(_bases(word) & VERBS)


def _is_thing(word: str) -> bool:
    """A form that is as good a noun: "request", "claims"."""
    word = word.lower()
    return word in AS_THINGS or word.endswith("s") and word[:-1] in AS_THINGS


def event_noun(phrase: str) -> bool:
    """Is the head of the phrase the name of something that happens? "the conclusion of the agreement"."""
    words = re.findall(r"[^\W\d_]+", phrase.lower())
    while words and words[0] in SMALL:
        words = words[1:]
    cut = next(
        (i for i, w in enumerate(words) if w in ("of", "by", "to", "in", "on", "for", "from", "with")),
        len(words),
    )
    if not words or not cut:
        return False
    head = words[cut - 1]
    if head in MOMENTS and cut < len(words):
        rest = words[cut + 1 :]
        return event_noun(" ".join(rest)) or bool(rest and rest[0] == "which")
    return head in EVENTS or (head.endswith("s") and head[:-1] in EVENTS)


def _acts_somewhere(phrase: str) -> bool:
    """ "the change enters into force": behind its subject a verb ends in s, and is no thing's name."""
    words = re.findall(r"[^\W\d_]+", phrase.lower())
    return any(
        w.endswith("s") and is_verb(w) and not _is_thing(w) and words[i] not in SMALL
        for i, w in enumerate(words[1:])
    )


def event(phrase: str, before: str, parties: tuple[str, ...]) -> str | None:
    """How the phrase names an event: "clause", "verb" or "noun". None when it names a thing only.
    `before`: the words of the quote in front of the phrase."""
    phrase = phrase.strip()
    if AUXILIARY.search(phrase):
        return "clause"
    party = "|".join(re.escape(p) for p in sorted({*parties, "parties", "party"}, key=len, reverse=True))
    subject = re.match(
        rf"(?:(?:the|an?|any|each|both)\s+)?(?:(?:{party})s?|he|she|it|they)\s+(?:\w+ly\s+)?(?P<verb>[a-z]+)\b"
        r"(?P<object>\s+(?:the|an?|any|his|her|its|their|that|to|whether|all|such|from)\b)?",
        phrase,
        re.IGNORECASE,
    )
    if subject and (is_verb(subject["verb"]) or subject["object"] and subject["verb"].endswith("s")):
        return "clause"
    if _acts_somewhere(phrase):
        return "clause"
    first = re.match(r"(?:not\s+)?(?:\w+ly\s+)?([a-z]+)", phrase, re.IGNORECASE)
    if first and first[1].lower() not in SMALL:
        if MODAL.search(before):
            return "verb"
        acting = re.search(rf"\b(?:{party})s?(?:\s+\w+ly)?\s*$", before, re.IGNORECASE)
        if is_verb(first[1]) and (acting or not _is_thing(first[1])):
            return "verb"
    return "noun" if event_noun(phrase) else None
