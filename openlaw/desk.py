"""One more line under an answer of v9.0. Whoever does not call this gets v9.0 unchanged.

The line is computed from the asker's own view, after v9.0 has answered and logged. It is
not sent to a language model.
"""

from collections.abc import Mapping

from v90 import service
from v90.base import rights
from v90.base.gate import CONCLUDED

from . import layer
from .questions import Question


def ask(
    session: service.Session,
    book: Mapping[str, Question],
    person: str,
    purpose: str,
    case: str,
    question: str,
) -> dict:
    """The answer of `session`, with `reading` and its line when a conclusion has an open question."""
    answer = session.ask(person, purpose, case, question)
    code = answer.get("rule")
    if code is None or answer["packet"].get("level") != CONCLUDED:
        return answer
    desk, rows = session.desk, session.cases.get(case, [])
    access = rights.decide(desk.policy, person, purpose, rows)
    # shortcut: judges the view a second time, since v9.0 does not hand its findings out
    sight = desk.look(rows, access)
    said = {code: sight.levels[code][1]}
    note = layer.qualify(book, rights.view(rows, access), sight.withheld, desk.dependencies, said).get(code)
    if note is None:
        return answer
    return {**answer, "text": [*answer["text"], layer.say(book, code, note)], "reading": note}
