import json

from lawkg import source
from research.linking import form, score
from v90.core.graph import catalog

FINAL = json.loads((form.HOME / "final.json").read_text(encoding="utf-8"))
CHOSEN = {e: set(v) - {form.NOTHING} for e, v in FINAL["answers"].items()}


def test_the_settled_links_answer_the_form_in_use():
    assert score.check(FINAL, "final").keys() == {e["id"] for e in form.page()["events"]}


def test_nothing_was_chosen_that_no_source_had_chosen():
    for event, chosen in CHOSEN.items():
        offered = {a for s in FINAL["sources"].values() for a in s["links"].get(event, [])}
        assert chosen <= offered, event


def test_every_link_and_every_dispute_has_a_reason():
    disputed = {e for s in FINAL["sources"].values() for e in s["links"]}
    traced = {e for e, chosen in CHOSEN.items() if chosen}
    assert disputed | traced == FINAL["why"].keys()
    assert {e for e, w in FINAL["why"].items() if w["level"] != "none"} == traced
    assert {w["level"] for w in FINAL["why"].values()} == {"stated", "partial", "none"}


def test_the_handwritten_links_are_those_of_the_rules():
    clauses, rules = {e["id"]: e["clause"] for e in form.items()["events"]}, catalog()
    hand = FINAL["sources"]["handwritten"]
    assert hand["links"].keys() == hand["rules"].keys()
    for event, code in hand["rules"].items():
        assert rules[code].clause == clauses[event]
        assert set(hand["links"][event]) <= {rules[code].a, rules[code].b} <= {None, *source.activities()}
