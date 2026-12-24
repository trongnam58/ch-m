"""The model sees passages, and a quote counts only inside one that was sent (K5)."""

import json
from types import SimpleNamespace

import pytest

from lawkg.document import flat
from v10 import find, passages, references

UNIT = "Art5(1)"
TEXT = flat(references.texts()[UNIT])
END = TEXT[-69:]


def asked(quote, question, seen):
    """A client whose second reply quotes `quote` from Article 5(1)."""

    def respond(body):
        if body["response_format"]["json_schema"]["name"] == "terms":
            return {"content": {"terms": question}}
        seen.append(json.loads(body["messages"][1]["content"]))
        return {"content": {"picks": [{"unit": UNIT, "role": "main", "quote": quote}]}}

    return SimpleNamespace(ask=respond)


def test_the_cuts_cover_the_provision_without_a_gap_or_an_overlap():
    for unit in references.texts():
        cuts = passages.cuts(unit)
        assert "".join(flat(references.texts()[unit])[p.start : p.end] for p in cuts) == flat(
            references.texts()[unit]
        )
        assert len({p.id for p in cuts}) == len(cuts)


def test_a_long_provision_is_sent_with_its_opening_words_within_the_budget():
    sent = passages.shown(UNIT, ["withdrawal"])
    assert sent.left_out and sent.text.startswith(TEXT[:80])
    assert sum(b - a for a, b in sent.spans) <= passages.BUDGET


def test_words_at_the_end_are_sent_when_the_question_is_about_them():
    """The end of Article 5(1) was never sent before, whatever the question."""
    sent = passages.shown(UNIT, find.tokens(END))
    assert END in sent.text and passages.holds(UNIT, sent, END)


def test_a_quote_from_a_passage_that_was_not_sent_does_not_count():
    sent = passages.shown(UNIT, find.tokens(END))
    a = next(p for p in passages.cuts(UNIT) if p.id in sent.left_out)
    hidden = TEXT[a.start : a.end].strip()
    assert hidden in TEXT and not passages.holds(UNIT, sent, hidden)
    assert passages.holds(UNIT, passages.whole(UNIT), hidden)


def test_a_quote_may_not_bridge_two_passages():
    sent = passages.shown(UNIT, find.tokens(END))
    a, b = sent.spans[0][1], sent.spans[1][0]
    assert a < b
    assert not passages.holds(UNIT, sent, TEXT[a - 20 : b + 20])
    assert not passages.holds(UNIT, sent, TEXT[a - 20 : a].strip() + passages.GAP + TEXT[b : b + 20].strip())


@pytest.mark.parametrize("where", ["sent", "left out"])
def test_through_the_search_itself(where):
    seen: list = []
    first = asked("", ["pre-contractual information", "annual percentage rate"], seen)
    find.choose(first, "pre-contractual information")
    sent = flat(seen[0]["provisions"][UNIT])
    inside = [TEXT[p.start : p.end].strip() for p in passages.cuts(UNIT)]
    quote = next(q for q in inside if (q in sent) == (where == "sent") and len(q) > 30)[:120]
    found = find.choose(
        asked(quote, ["pre-contractual information", "annual percentage rate"], []),
        "pre-contractual information",
    )
    assert any(p["unit"] == UNIT for p in found or []) == (where == "sent")
