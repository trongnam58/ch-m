"""Small reproducible R07 illustration. Synthetic events only, no model calls or file writes."""

import argparse
import json
from typing import NamedTuple

from lawkg import extract, join, readings, review
from lawkg.tests.test_join import ONLINE, SENT, YES, drafted
from openlaw import questions
from v90.core.sql import NO, OFF, UNK, sql
from v90.core.sql import YES as PASS


class NextStep(NamedTuple):
    action: str
    default: str | None = None
    alternate: str | None = None


def next_step(q, rows, *, allowed=True, content_present=False):
    """One synthetic case, one accepted offer, complete timestamps. No legal verdict."""
    if not allowed:
        return NextStep("ROUTE_TO_AUTHORIZED_REVIEW")
    book = questions.parse({q.name: q.data})
    a = sql(rows, True)[q.rule]
    b = sql(questions.read_as(book, rows, [q.name]), True)[q.rule]
    if UNK in (a, b):
        action = "CHECK_LINK_OR_SOURCE"
    elif a != b:
        action = "ASK_POLICY_ONCE"
    elif a == OFF:
        action = "NO_TRIGGER_OBSERVED"
    elif a == NO:
        action = "CHECK_TRACE_COMPLETENESS"
    elif a == PASS:
        action = "REVIEW_CONTENT" if content_present else "REQUEST_CONTENT"
    else:
        raise ValueError((a, b))
    return NextStep(action, a, b)


def trace(channel, *, accepted="A", other=SENT):
    steps = [("O_Create Offer", 0, "A"), ("O_Create Offer", 1, "B")]
    if channel:
        steps.append((channel, 2, accepted))
    steps.extend([(other, 3, "B"), (YES, 4, accepted)])
    rows = readings._trace(steps)
    for i, row in enumerate(rows[2:], 2):
        row["EventID"] = f"event-{i}"
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", action="store_true", help="Reuse the existing LawKG draft offline.")
    if parser.parse_args().draft:
        state = json.loads((review.RESULTS / "draft.json").read_text(encoding="utf-8"))
        clauses = extract.rechecked(state["clauses"])
    else:
        clauses = drafted()  # fixed replies from the existing unit test
    (q,) = [q for q in join.questions_for(clauses) if q.rule == "R07" and join.supported(q)]
    print(q.data["ask"])
    # Q1 is only a reference for the example. Its transformation is not fed to next_step.
    assert join.handwritten(q) == "Q1"
    cases = [
        ("online A", trace(ONLINE), {}, NextStep("ASK_POLICY_ONCE", NO, PASS)),
        ("đổi kênh B", trace(ONLINE, other=ONLINE), {}, NextStep("ASK_POLICY_ONCE", NO, PASS)),
        ("thư A", trace(SENT), {}, NextStep("REQUEST_CONTENT", PASS, PASS)),
        ("đã có tài liệu A", trace(SENT), {"content_present": True}, NextStep("REVIEW_CONTENT", PASS, PASS)),
        ("chỉ B gửi", trace(None), {}, NextStep("CHECK_TRACE_COMPLETENESS", NO, NO)),
        ("thiếu ID", trace(SENT, accepted=None), {}, NextStep("CHECK_LINK_OR_SOURCE", UNK, UNK)),
        ("không có mốc nhận", trace(SENT)[:-1], {}, NextStep("NO_TRIGGER_OBSERVED", OFF, OFF)),
        ("hạn chế 1", trace(ONLINE), {"allowed": False}, NextStep("ROUTE_TO_AUTHORIZED_REVIEW")),
        ("hạn chế 2", trace(None), {"allowed": False}, NextStep("ROUTE_TO_AUTHORIZED_REVIEW")),
    ]
    for label, rows, flags, expected in cases:
        observed = next_step(q, rows, **flags)
        if observed != expected:
            raise AssertionError((label, observed, expected))
        print(f"{label:20}  {observed.default or '-':10}  {observed.alternate or '-':10}  {observed.action}")
    print(f"{len(cases)} ca giả lập khớp kỳ vọng thiết kế. Chưa đo hiệu quả với người duyệt.")


if __name__ == "__main__":
    main()
