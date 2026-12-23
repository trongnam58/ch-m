"""Does a conclusion of v9.0 survive the other ways to read the law?

The conclusion itself is an input and is never changed. Each possible log that v9.0
considers is judged under every reading of the rule, and the note says what came out:

HOLDS     no reading turns the conclusion into a violation
DEPENDS   some reading does, or turns a violation into none; names the questions
UNSEEN    another reading needs an activity type this person may not see
LOG_ONLY  a violation under every reading, on this log

LOG_ONLY is kept apart from HOLDS on purpose. A violation under every reading rests on
records that are missing everywhere, and that is what a lost record looks like too.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import NamedTuple

from v90 import repair
from v90.judge import CAP
from v90.logic.assumptions import NO, UNK, VERDICTS, activities

from . import questions
from .questions import Question

HOLDS, DEPENDS, UNSEEN, LOG_ONLY = "HOLDS", "DEPENDS", "UNSEEN", "LOG_ONLY"
STATUSES = (HOLDS, DEPENDS, UNSEEN, LOG_ONLY)
WORDS = {
    HOLDS: "Không câu trả lời nào cho các chỗ luật còn để ngỏ làm kết luận này thành vi phạm.",
    DEPENDS: "Kết luận này tùy cách hiểu luật. Cần hỏi người am hiểu luật: {asks}",
    UNSEEN: "Quy tắc này có chỗ luật còn để ngỏ: {asks} Phần bạn được xem không đủ để biết kết luận có đổi không.",
    LOG_ONLY: "Mọi cách hiểu đang để ngỏ đều ra không đạt trên nhật ký này, nhưng nhật ký có thể thiếu bản ghi. "
    "Cần đối chiếu {evidence}.",
}


class Note(NamedTuple):
    status: str
    questions: tuple[str, ...]  # those the conclusion turns on, for DEPENDS


def broken(verdict: str) -> bool | None:
    return None if verdict == UNK else verdict == NO


def verdicts(book: Mapping[str, Question], log: Sequence[Mapping], codes: Iterable[str]) -> dict[str, dict]:
    """rule -> reading -> verdict on one possible log, judged as v9.0 judges it."""
    done, out = {}, {}
    for code in codes:
        out[code] = {}
        for yes in questions.readings(book, code):
            if yes not in done:
                rows = questions.read_as(book, log, yes)
                done[yes] = done[()] if yes and rows is log else repair._judged(rows)
            out[code][yes] = done[yes][code]
    return out


def compare(said: str, worlds: Sequence[Mapping]) -> Note:
    """`worlds`: reading -> verdict, for each possible log."""
    found = {broken(v) for w in worlds for v in w.values()} | {broken(said)}
    if len(found) == 1:
        return Note(LOG_ONLY if said == NO else HOLDS, ())
    turns = {
        q
        for w in worlds
        for yes in w
        for q in yes
        if broken(w[yes]) != broken(w[tuple(x for x in yes if x != q)])
    }
    return Note(DEPENDS, tuple(sorted(turns)))


def qualify(
    book: Mapping[str, Question],
    rows: Sequence[Mapping],  # what the person sees
    hidden: frozenset,  # activity types withheld from them
    known: repair.Dependencies,
    said: Mapping[str, str],  # rule -> what v9.0 concluded
) -> dict[str, Note]:
    """A note for each conclusion on a rule that has an open question.

    None where v9.0 did not try every possible log and those it tried agree: one more might not.
    """
    said = {k: v for k, v in said.items() if v in VERDICTS and questions.of(book, k)}
    blind = {k for k in said if hidden & activities(k).union(*(book[q].reads for q in questions.of(book, k)))}
    open_ = [k for k in said if k not in blind]
    logs, repaired = repair.worlds(rows, known) if open_ else ([], set())
    worlds = [verdicts(book, w, open_) for w in logs]
    out = {k: Note(UNSEEN, ()) for k in blind}
    out |= {k: compare(said[k], [w[k] for w in worlds]) for k in open_}
    capped = any(kind == CAP for kind, _ in repaired)
    return {k: n for k, n in out.items() if not (capped and n.status in (HOLDS, LOG_ONLY))}


def say(book: Mapping[str, Question], code: str, note: Note) -> str:
    """One Vietnamese line. Built from the rule's public questions, never from the case."""
    names = note.questions or questions.of(book, code)
    return WORDS[note.status].format(
        asks=" ".join(book[q].ask for q in names),
        evidence="; ".join(dict.fromkeys(book[q].evidence for q in names)),
    )


def settled(table: Mapping, asked: frozenset) -> bool:
    """Whatever the answers to `asked` are, the readings left agree."""
    groups = {}
    for yes, v in table.items():
        groups.setdefault(asked.intersection(yes), set()).add(broken(v))
    return all(len(g) == 1 for g in groups.values())


def rank(tables: Sequence[Mapping]) -> list[tuple[str, int]]:
    """Greedy: the question that settles most verdicts next, and how many are settled then."""
    left, asked, out = {q for t in tables for yes in t for q in yes}, frozenset(), []
    while left:
        score = {q: sum(settled(t, asked | {q}) for t in tables) for q in left}
        best = min(left, key=lambda q: (-score[q], q))
        asked, left = asked | {best}, left - {best}
        out.append((best, score[best]))
    return out
