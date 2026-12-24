"""Norms found by sentence patterns, without a model. A baseline, and a way to run the whole flow offline.

The patterns know a few plain shapes: "before Y, the creditor shall X", "the creditor shall not X before
Y", "the creditor shall X within 14 days of Y". Every other sentence with a verb of duty becomes a norm
about content, which no log can check. What comes out passes the same checks as the draft of a model and
is marked as made by patterns. Which activity records an event is not read from the law. It comes from a
table a person wrote.
"""

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from . import capability, effects, grounds, lexicon, readings, source, verify

BY = "mẫu câu, không phải LLM"
UNMAPPED = "Bảng nối chưa có sự kiện này."
CUE = r"(?:before|prior to)"
MODAL = r"(?P<modal>shall|must|is required to|are required to)\b(?P<no>\s+not\b)?"
# Inside "Member States shall require that the creditor informs ..." the verb of the party stands alone.
BARE = rf"(?:{MODAL}|(?=\s+[a-z]))"
# Not "shall prohibit", and not "that no creditor ...": a bare verb there would be read the wrong way round.
STATED = re.compile(
    r"\bMember States shall (?:also |further )?(?:ensure|require|provide) that\b(?!\s+no\b),?"
)
END = r"(?=[.;]|$)"


def _party(parties: Sequence[str]) -> str:
    names = "|".join(re.escape(p) for p in sorted(set(parties) - {"unstated"}, key=len, reverse=True))
    return rf"(?:[Tt]he|[Aa]ny|[Aa]n?|[Ee]ach|[Ee]very|[Aa]ll)?\s*(?P<who>{names})s?(?P<beside>(?:,? and,? [^.;]{{0,80}}?)?)"


def _verb_first(words: str) -> str:
    """Drops what stands between the verb of duty and the act: "shall, on the basis of ..., provide"."""
    if not words.lstrip().startswith(","):
        return words.strip()
    for m in re.finditer(r",\s+(?P<verb>[a-z]+)\b", words):
        verb = m["verb"]
        if lexicon.is_verb(verb) and not verb.endswith(("ed", "ing")) and verb not in lexicon.AS_THINGS:
            return words[m.start("verb") :].strip()
    return ""


def _required(sentence: str) -> tuple[int, str]:
    """(where the clause of the party starts, what may stand between the party and its verb)"""
    m = STATED.search(sentence)
    return (m.end(), BARE) if m else (0, MODAL)


def _find(pattern: str, sentence: str, start: int) -> re.Match | None:
    """A search from `start`, so that "Member States shall require" is not itself taken for the duty."""
    return re.compile(pattern).search(sentence, start)


def _acting(words: str) -> str:
    """The act that `words` open with. "" when their first word is no verb."""
    act = _verb_first(words)
    first = re.match(r"(?:not\s+)?([a-z]+)", act)
    return act if first and lexicon.is_verb(first[1]) else ""


def _between(sentence: str, party: str) -> Iterator[dict]:
    """ "the creditor shall, before Y, X": the time stands between the party and what it does."""
    start, verb = _required(sentence)
    m = _find(
        rf"{party}(?:\s+{MODAL})?,\s+(?:in good time\s+)?{CUE}\s+(?P<later>[^,;.]+),\s+(?P<act>[a-z]+\b[^.;]*){END}",
        sentence,
        start,
    )
    if m and (m["modal"] or verb == BARE) and (act := _acting(m["act"])):
        yield _order(sentence[: m.end()], m, act)


def _norm(quote: str, **more: object) -> dict:
    empty = {"earlier": [], "later": "", "limit": "", "condition": "", "meaning": ""}
    return empty | {"quote": quote.strip(), "bearer": "unstated", "modality": "obligation"} | more


def _orders(sentence: str, party: str) -> Iterator[dict]:
    start, verb = _required(sentence)
    yield from _between(sentence, party)
    first = re.search(
        rf"\b(?i:{CUE})\s+(?P<later>[^,;.]+),\s+(?:{party}\s+(?:{MODAL}(?P<act>[^.;]+)|(?P<does>[a-z]+s\b[^.;]*))){END}",
        sentence,
    )
    if first:
        act = _verb_first(first["act"]) if first["act"] else first["does"]
        # Keep the list as evidence, not just the first item before a semicolon.
        if ":" in act:
            yield _order(sentence, first, act.partition(":")[0])
        else:
            yield _order(sentence[: first.end()], first, act)
    last = _find(
        rf"{party}\s*{verb}(?!\s+be\b)(?P<act>[^.;]+?)\s+{CUE}\s+(?P<later>[^,;.]+)", sentence, start
    )
    if last and (act := _verb_first(last["act"]) if last["modal"] else _acting(last["act"])):
        yield _order(sentence[: last.end()], last, act)
    passive = re.search(
        rf"(?:^|,\s+)(?P<act>(?:[Tt]he|[Aa]ny|[Aa]n?|[Ss]uch|[Nn]o)\s[^,;.]*?\s{MODAL}\s+be\s[^.;]+?),?\s+{CUE}\s+(?P<later>[^,;.]+)",
        sentence,
    )
    if passive and not first and not last:
        yield _norm(
            sentence[: passive.end()],
            kind="order",
            modality="prohibition" if passive["no"] else "obligation",
            earlier=[passive["act"].strip()],
            later=passive["later"].strip(),
        )


def _order(quote: str, m: re.Match, act: str) -> dict:
    found = m.groupdict()
    return _norm(
        quote,
        bearer=found["who"],
        kind="order",
        modality="prohibition" if found["no"] else "obligation",
        earlier=[act.strip(" ,")] if act else [],
        later=found["later"].strip(),
    )


def _windows(sentence: str, party: str) -> Iterator[dict]:
    """ "shall X no later than 30 days after Y", and "Within 14 days of Y, the creditor shall X"."""
    for due in verify.DUE.finditer(sentence):
        rest = re.match(
            r"\s*(?:the\s+(?:day|date)\s+(?:of|on which)\s+)?(?P<start>[^,;.]+)", sentence[due.end() :]
        )
        start, verb = _required(sentence)
        bound = next(
            (m for m in verify.BOUNDED.finditer(sentence) if m.start() <= due.start() < m.end()), None
        )
        cut = bound.start() if bound else due.start()
        head = _find(rf"{party}\s*{verb}(?P<act>[^.;]+)$", sentence[:cut], start)
        tail = re.search(rf"^[^,;.]*,\s+{party}\s+{MODAL}(?P<act>[^.;]+){END}", sentence[due.end() :])
        m = head or tail
        if bound and not m:
            # Descriptive only. Preserve the complete anchor including any
            # alternatives. A one-sided deadline cannot execute this interval.
            passive = re.match(
                r"^(?:The|That|A) [^,;.]+? shall (?P<act>be [a-z]+ed\b[^.;]*)$", sentence[:cut]
            )
            if passive and rest:
                yield _norm(
                    sentence,
                    kind="window",
                    earlier=[sentence[due.end() :].strip(" .")],
                    later=passive["act"].strip(" ,"),
                    limit=bound[0],
                )
            continue
        if not m or not rest or not (m["modal"] or _acting(m["act"])):
            continue
        act = re.sub(
            r"[\s,]*(?:and\s+)?(?:within|no later than|not later than|at the latest|in)\s*$", "", m["act"]
        )
        end = due.end() + (rest.end() if head else tail.end())
        yield _norm(
            sentence[:end],
            bearer=m["who"],
            kind="window",
            modality="prohibition" if m["no"] else "obligation",
            earlier=[rest["start"].strip()],
            later=_verb_first(act),
            limit=bound[0] if bound else _period(due[0]),
        )


def _period(words: str) -> str:
    return verify.DURATION.search(words)[0]


def _points(name: str, text: str) -> Iterator[dict]:
    """ "he shall: (a) ...; and (b) pay ... no later than 30 days after Y": the duty stands before the list."""
    law = source.imported()
    for n in law.graph["nodes"] if law else ():
        p = n["props"]
        if n["label"] != "Point" or p["unit"] != name:
            continue
        if not p.get("lead"):
            continue
        lead = text[p["lead"][-1][0] : p["lead"][-1][1]]
        words = text[p["start"] : p["end"]]
        duty, due = (re.search(r"\b(?:shall|must)(?P<no>\s+not)?\s*:\s*$", lead), verify.DUE.search(words))
        if not duty or not due:
            continue
        rest = re.match(
            r"\s*(?:the\s+(?:day|date)\s+(?:of|on which)\s+)?(?P<start>[^,;.]+)", words[due.end() :]
        )
        act = re.match(r"\(\w+\)\s+(?P<act>[^,;.]+)", words)
        if not rest or not act:
            continue
        start = p["lead"][-1][0] + len(re.match(r"(?:\d+[a-z]?\.\s+)?", lead)[0])
        yield _norm(
            text[start : p["start"] + due.end() + rest.end()],
            kind="window",
            modality="prohibition" if duty["no"] else "obligation",
            earlier=[rest["start"].strip()],
            later=act["act"].strip(),
            limit=_period(due[0]),
        )


def _states_effect(sentence: str, parties: Sequence[str]) -> bool:
    """ "This Directive shall apply to ...": it says what follows and tells no party to act."""
    acts = grounds.actor(_norm(sentence, kind="content"), parties)
    return grounds.main_modality(sentence) == verify.DEEMING and not acts


def _content(sentence: str, parties: Sequence[str]) -> dict:
    """Everything else. The verb tells the kind of norm, and the subject, if there is one, who acts."""
    first = verify.DUTY.search(sentence)
    if first and verify.DEEMED.match(sentence, first.start()) or _states_effect(sentence, parties):
        modality = verify.DEEMING
    elif grounds.main_modality(sentence) == "right":
        modality = "right"
    elif verify.BANNED.search(sentence) and (
        grounds.main_modality(sentence) == "prohibition"
        or not verify.DUTY.search(verify.BANNED.sub("", sentence))
    ):
        modality = "prohibition"
    else:
        modality = "right" if not first or re.search(r"\bshall have a period\b", sentence) else "obligation"
    made = _norm(sentence, kind="content", modality=modality)
    who = grounds.actor(made, parties)
    if who == "Member State" and verify.ENSURE.search(sentence):
        body = made | {"quote": sentence[verify.ENSURE.search(sentence).end() :]}
        who = grounds.actor(body, parties)
    told = who and verify.wrong_bearer(who, sentence, parties)
    return made | {"bearer": who if who and not told else "unstated"}


def _finished(norm: dict, text: str) -> dict:
    """With the period and the condition the checks ask for."""
    if norm["kind"] == "order" or not norm["limit"]:
        found = [
            m.span() for pattern in (verify.DURATION, verify.BOUNDED) for m in pattern.finditer(norm["quote"])
        ]
        norm = norm | {"limit": norm["quote"][min(found)[0] : max(found)[1]] if found else ""}
    lost = verify.lost_condition(norm["quote"], [], text)
    return norm | {"condition": lost[0] if lost else ""}


def _expiry(sentence: str) -> Iterator[dict]:
    """A period expires. Nobody owes an action when it does."""
    m = re.search(r"\bperiod shall (?:in any event )?(expire)\s+", sentence, re.IGNORECASE)
    if not m:
        return
    due = verify.DUE.search(sentence, m.end())
    if due and verify.DURATION.match(sentence, m.end()):
        anchor = sentence[due.end() :].strip(" .")
        if anchor:
            yield _norm(sentence, kind="window", modality=verify.DEEMING, earlier=[anchor], later=m[1])


def norms(name: str, text: str, parties: Sequence[str]) -> list[dict]:
    """Each sentence of duty gives the first shape that passes the checks, or else a norm of content."""
    out, party = [], _party(parties)
    items = [_finished(n, text) for n in _points(name, text)]
    for a, b in effects.sentences(text):
        sentence = text[a:b]
        if re.fullmatch(r"\d+[a-z]?\.", sentence) or not (
            verify.DUTY.search(sentence) or verify.POWER.search(sentence)
        ):
            continue
        found = (
            tuple(_expiry(sentence))
            if _states_effect(sentence, parties)
            else (*_orders(sentence, party), *_windows(sentence, party))
        )
        shapes = [_finished(n, text) for n in found]
        sound = [n for n in shapes if not verify.problems(n, text, parties)]
        out.append(sound[0] if sound else _finished(_content(sentence, parties), text))
    out += items
    return [n | {"problems": verify.problems(n, text, parties)} for n in out]


# --- the table of activities ----------------------------------------------------------------


def table(path: Path) -> list[dict]:
    """[{words, options: [{activities, gap}], missing}], written by a person who knows the log."""
    rows, known = json.loads(path.read_text(encoding="utf-8")), set(source.activities())
    if not isinstance(rows, list):
        raise TypeError(f"{path}: cần danh sách các dòng ánh xạ")
    for i, row in enumerate(rows, 1):
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("words"), str)
            or not row["words"].strip()
            or not isinstance(row.get("options"), list)
            or not isinstance(row.get("missing", ""), str)
            or (not row["options"] and not row.get("missing", "").strip())
        ):
            raise ValueError(
                f"{path}: dòng {i} cần cụm từ, danh sách lựa chọn và lý do nếu không có lựa chọn"
            )
        seen = set()
        for option in row["options"]:
            if (
                not isinstance(option, dict)
                or not isinstance(option.get("activities"), list)
                or not option["activities"]
                or not all(isinstance(a, str) for a in option["activities"])
            ):
                raise ValueError(f"{path}: dòng {i} cần danh sách activities và gap dạng chữ")
            if unknown := set(option["activities"]) - known:
                raise ValueError(
                    f"{path}: {row['words']!r} dùng hoạt động không có trong nhật ký: {sorted(unknown)}"
                )
            if set(option) != {"activities", "gap"} or not isinstance(option.get("gap"), str):
                raise ValueError(f"{path}: dòng {i} mỗi lựa chọn chỉ gồm activities và gap dạng chữ")
            group = frozenset(option["activities"])
            if group in seen or len(group) != len(option["activities"]):
                raise ValueError(f"{path}: dòng {i} có hoạt động hoặc lựa chọn trùng lặp")
            seen.add(group)
    return rows


def link(events: Mapping[str, str], rows: Sequence[Mapping]) -> dict[str, dict]:
    """For each event the entry with the longest words it holds."""
    out = {}
    for event, words in events.items():
        found = [
            r
            for r in rows
            if re.search(
                r"(?<!\w)" + re.escape(r["words"].strip()) + r"(?!\w)",
                words,
                re.IGNORECASE,
            )
        ]
        width = max((len(r["words"].strip()) for r in found), default=0)
        ties = [r for r in found if len(r["words"].strip()) == width]
        best = ties[0] if ties else None
        if any(
            r["options"] != best["options"] or r.get("missing", "") != best.get("missing", "")
            for r in ties[1:]
        ):
            out[event] = {
                "options": [],
                "missing": "Các dòng ánh xạ mâu thuẫn, cần đối chiếu.",
            }
            continue
        out[event] = (
            {"options": best["options"], "missing": best.get("missing", "")}
            if best
            else {"options": [], "missing": UNMAPPED}
        )
    return out


def draft(name: str, rows: Sequence[Mapping]) -> dict:
    """The same shape as extract.draft, made without a model."""
    text = source.clause(name).text
    parties = source.parties() if source.imported() else verify.BEARERS
    named = {f"{name}.N{i}": n for i, n in enumerate(norms(name, text, parties), 1)}
    usable = {k: n for k, n in named.items() if not n["problems"] and capability.linkable(n)}
    events = {e: t for k, n in usable.items() for e, t in readings.event_ids(k, n).items()}
    return {"norms": named, "links": link(events, rows), "first_try": None, "tries": 0, "by": BY}
