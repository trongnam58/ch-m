"""The questions as nodes: nothing dangling, and a path from a rule to law and to evidence."""

import pytest

from openlaw import graph, questions
from v90.core.graph import catalog

BOOK = questions.load()


def test_a_rule_leads_to_its_clause_its_questions_and_their_evidence():
    kg = graph.build(BOOK)
    for code in sorted({c for q in BOOK.values() for c in q.rules}):
        found = graph.trace(kg, code)
        assert found["clause"] == catalog()[code].clause and found["text"]
        assert tuple(found["questions"]) == questions.of(BOOK, code)
        assert all(q["ask"] and q["evidence"] for q in found["questions"].values())


def test_the_policy_graph_is_kept_whole():
    from lawkg import source

    kept = {n["id"] for n in source.policy()["policy"]["nodes"]}
    assert kept <= graph.build(BOOK).node_index().keys()


def test_a_question_about_no_known_rule_cannot_enter():
    with pytest.raises(KeyError):
        graph.build({"Q1": BOOK["Q1"]._replace(rules=("R99",))})
