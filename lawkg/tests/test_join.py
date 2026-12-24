"""From the words of the law to the question the readings layer asks, with nothing written by hand."""

import json

import pytest

from lawkg import extract, join, review
from openlaw import layer, questions
from v90 import facts
from v90.logic.assumptions import UNK

from .test_pipeline import Model, event, option

SENT, ONLINE, YES = "O_Sent (mail and online)", "O_Sent (online only)", "O_Accepted"
QUOTE = (
    "In good time before the consumer is bound by any credit agreement or offer, the creditor and, where "
    "applicable, the credit intermediary shall, on the basis of the credit terms and conditions offered by the "
    "creditor and, if applicable, the preferences expressed and information supplied by the consumer, provide "
    "the consumer with the information needed to compare different offers"
)
NORM = {
    "quote": QUOTE,
    "meaning": "m",
    "bearer": "creditor",
    "modality": "obligation",
    "kind": "order",
    "earlier": ["provide the consumer with the information needed to compare different offers"],
    "later": "the consumer is bound by any credit agreement or offer",
    "limit": "In good time",
    "condition": "",
}


def drafted(earlier=(SENT, ONLINE), later=(YES,)):
    events = [
        event("Art5(1).N1.E1", option(*earlier), missing="bản thông tin đã gửi"),
        event("Art5(1).N1.E2", option(*later)),
    ]
    return {"Art5(1)": extract.draft(Model({"norms": [NORM]}, {"events": events}), "Art5(1)")}


def test_the_generated_question_is_the_change_the_handwritten_one_makes():
    (found,) = join.questions_for(drafted())
    assert found.rule == "R07" and found.norm == "Art5(1).N1"
    made, hand = (questions.parse({found.name: found.data})[found.name], questions.load()["Q1"])
    assert (made.change, made.reads, made.now) == (hand.change, hand.reads, hand.now)
    assert made.evidence == "bản thông tin đã gửi"
    assert join.handwritten(found) == "Q1"


def test_an_activity_the_layer_cannot_read_is_shown_and_not_asked():
    found = join.questions_for(drafted(earlier=(SENT, "O_Returned")))
    assert [(q.activity, join.supported(q)) for q in found] == [("O_Returned", False)]


def test_a_new_question_is_not_taken_for_a_handwritten_one():
    (found,) = join.questions_for(drafted(earlier=(SENT, "A_Submitted")))
    assert join.supported(found) and join.handwritten(found) is None


def test_a_draft_that_reads_the_rule_as_it_stands_asks_nothing():
    assert join.questions_for(drafted(earlier=(SENT,))) == []


@pytest.mark.parametrize("change", [{"later": ("A_Pending",)}, {"earlier": (ONLINE,)}])
def test_a_norm_about_other_events_is_not_joined(change):
    assert join.questions_for(drafted(**change)) == []


def test_a_conditional_norm_says_so_in_the_question():
    state = drafted()
    norm = state["Art5(1)"]["norms"]["Art5(1).N1"] | {"condition": "Where applicable"}
    state["Art5(1)"]["norms"]["Art5(1).N1"] = norm
    (found,) = join.questions_for(state)
    assert '"Where applicable"' in found.data["ask"]


def test_a_refused_norm_is_never_joined():
    state = drafted()
    state["Art5(1)"]["norms"]["Art5(1).N1"]["problems"] = ["x"]
    assert join.questions_for(state) == []


def test_every_note_leads_back_to_the_words_of_the_law():
    state = drafted()
    (found,) = join.questions_for(state)
    path = join.trace(state, found)
    assert [step for step, _ in path] == ["Khoản", "Câu luật", "Sự kiện", "Hoạt động", "Quy tắc", "Câu hỏi"]
    assert dict(path)["Câu luật"] == QUOTE and dict(path)["Khoản"] == "Art5(1)"


def test_the_notes_equal_those_of_the_handwritten_question():
    world, (found,) = facts.dev(), join.questions_for(drafted())
    book = questions.parse({found.name: found.data})
    hand = {"Q1": questions.load()["Q1"]._replace(rules=("R07",))}
    seen = set()
    for case in sorted(world.base.clean)[:25]:
        for rows in (world.base.clean[case], world.base.clean[case][::2]):
            for said in ("SATISFIED", "VIOLATION"):
                args = rows, frozenset(), world.known[case][0], {"R07": said}
                made, wanted = layer.qualify(book, *args), layer.qualify(hand, *args)
                assert {k: n.status for k, n in made.items()} == {k: n.status for k, n in wanted.items()}
                seen |= {n.status for n in made.values()}
    assert len(seen) > 1 and UNK not in seen


def test_the_saved_draft_gives_the_same_question():
    path = review.RESULTS / "draft.json"
    if not path.is_file():
        pytest.skip("no draft on this computer")
    state = extract.rechecked(json.loads(path.read_text(encoding="utf-8"))["clauses"])
    found = join.questions_for(state)
    assert [(q.rule, join.handwritten(q)) for q in found] == [("R07", "Q1")]
