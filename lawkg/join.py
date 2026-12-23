"""From a drafted norm to a question of the readings layer, without a hand in between.

A norm of the law and a rule of v9.0 speak of the same thing when they cite the same clause and
order the same two events. Where the draft lets another activity stand for the first event, the
law leaves open what the rule has settled. That becomes a question in the format of openlaw/,
which judges it with its own code. The rule and the verdicts of v9.0 are not touched.
"""

from collections.abc import Mapping
from typing import NamedTuple

from openlaw import questions
from v90.core.graph import catalog

from . import readings


class Joined(NamedTuple):
    name: str
    norm: str
    rule: str
    activity: str  # the one the law may allow and the rule does not count
    data: dict  # one entry of a book of questions


def _ask(norm: Mapping, clause: str, activity: str) -> str:
    when = f' Khoản này chỉ áp dụng: "{norm["condition"]}".' if norm["condition"] else ""
    return f'Theo {clause}, "{activity}" có tính là "{norm["earlier"][0]}" không?{when}'


def questions_for(clauses: Mapping[str, Mapping]) -> list[Joined]:
    """One question for each activity that a reading of the law counts and the matching rule does not."""
    out: dict[tuple[str, str], Joined] = {}
    for clause, drafted in clauses.items():
        rules = {
            k: r
            for k, r in catalog().items()
            if r.clause == clause and r.template == "Precedence" and not r.days and not r.guard
        }
        for name, norm in drafted["norms"].items():
            if norm["kind"] != readings.ORDER or len(norm["earlier"]) != 1:
                continue
            # Whether the draft says "either counts" or "auditors disagree", the same is left open.
            group = readings.of(drafted, name)
            first = dict.fromkeys(a for r in group for a in r.earlier[0])
            last = {a for r in group for a in r.later}
            for code, rule in rules.items():
                if rule.a not in first or rule.b not in last:
                    continue
                for other in first:
                    if other == rule.a or other in last or (code, other) in out:
                        continue
                    data = {
                        "rules": [code],
                        "ask": _ask(norm, clause, other),
                        "now": "không",
                        "evidence": drafted["links"][f"{name}.E1"]["missing"] or "chứng từ của bước này",
                        "reads": [other],
                        "change": {"kind": "treat_as", "activity": other, "as": rule.a},
                    }
                    out[code, other] = Joined(f"L{len(out) + 1}", name, code, other, data)
    return list(out.values())


def trace(clauses: Mapping[str, Mapping], q: Joined) -> list[tuple[str, str]]:
    """The way from a note back to the words of the law."""
    norm, rule = clauses[catalog()[q.rule].clause]["norms"][q.norm], catalog()[q.rule]
    return [
        ("Khoản", rule.clause),
        ("Câu luật", norm["quote"]),
        ("Sự kiện", f"{norm['earlier'][0]} → {norm['later']}"),
        ("Hoạt động", f"{rule.a} hoặc {q.activity} → {rule.b}"),
        ("Quy tắc", f"{q.rule}: {rule.template}({rule.a}, {rule.b})"),
        ("Câu hỏi", q.data["ask"]),
    ]


def supported(q: Joined) -> bool:
    """openlaw reads only some activity types. A question about another one is shown, not asked."""
    return q.activity in questions.VOCABULARY


def handwritten(q: Joined) -> str | None:
    """The handwritten question that asks the same of the same rule. None when it is a new one."""
    made = questions.parse({q.name: q.data})[q.name]
    return next(
        (
            name
            for name, hand in questions.load().items()
            if q.rule in hand.rules
            and (made.change, made.reads, made.now) == (hand.change, hand.reads, hand.now)
        ),
        None,
    )
