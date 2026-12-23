import pytest

from lawkg import source
from v10 import references as r


def cited(text, home="Art9(9)"):
    return {(c.target, c.act) for c in r.citations(home, text)}


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (
            "under Article 4(1) and Articles 6 to 8",
            {("Art4(1)", ""), ("Art6", ""), ("Art7", ""), ("Art8", "")},
        ),
        ("Article 3(1) and (2) of Directive 2002/65/EC", {("Art3(1)", "2002/65"), ("Art3(2)", "2002/65")}),
        (
            "Article 3, paragraphs (1) and (2) of Directive 2002/65/EC",
            {("Art3(1)", "2002/65"), ("Art3(2)", "2002/65")},
        ),
        ("Article 2(3), (5) or (6)", {("Art2(3)", ""), ("Art2(5)", ""), ("Art2(6)", "")}),
        ("Section C of Annex I to Directive 2004/39/EC", {("AnnexI", "2004/39")}),
        ("Part I of Annex I", {("AnnexI", "")}),
        ("the right under paragraphs 1, 3 and 4", {("Art9(1)", ""), ("Art9(3)", ""), ("Art9(4)", "")}),
        ("Article 4(2)(a) to (c), Article 6", {("Art4(2)", ""), ("Art6", "")}),
        ("Article 16 of Directive 2008/48/EC", {("Art16", "")}),
        (
            "Article 6 of Directive 2002/65/EC and Article 3(3)(b) of that Directive",
            {("Art6", "2002/65"), ("Art3(3)", "2002/65")},
        ),
        ("points (c) and (h) of paragraph (1) of this Article", {("Art9(1)", "")}),
        ("within 14 days, Article 5 applies", {("Art5", "")}),
    ],
)
def test_a_citation_names_its_own_act(text, want):
    assert cited(text) == want


def test_thereof_and_coordination_follow_the_act_named_nearby():
    text = source.policy()["policy"]
    text = next(n["props"]["text"] for n in text["nodes"] if n["id"] == "Art25(2)")
    assert cited(text) == {
        ("Art5a(1)", "1999/468"), ("Art5a(2)", "1999/468"), ("Art5a(3)", "1999/468"),
        ("Art5a(4)", "1999/468"), ("Art7", "1999/468"), ("Art8", "1999/468"),
    }  # fmt: skip


def test_the_graph_holds_four_references_to_other_acts():
    wrong = {(e["source"], e["target"]) for e in r.wrong_edges()}
    assert wrong == {("Art25(2)", "Art5"), ("Art25(2)", "Art8"), ("Art5(2)", "Art3"), ("Art2(2)", "AnnexI")}


def test_every_other_edge_of_the_graph_is_found_again():
    graph = source.policy()["policy"]
    old = {(e["source"], e["target"]) for e in graph["edges"] if e["type"] == "REFERS_TO"}
    found = {(c.source, r.node(c.target)) for c in r.all_citations() if not c.act}
    assert old - found == {(e["source"], e["target"]) for e in r.wrong_edges()}


def limits(clause):
    return {(x.source, x.kind) for x in r.limits(clause)}


def test_a_list_of_the_only_applicable_articles_limits_those_left_out():
    # Article 2(3): for overdrafts only Articles 1 to 3, 4(1) ... 6 to 9 ... apply. Article 5 is missing.
    assert ("Art2(3)", r.LEFT_OUT) in limits("Art5(1)")
    assert ("Art2(3)", r.LEFT_OUT) not in limits("Art6(1)")
    assert ("Art2(3)", r.LEFT_OUT) not in limits("Art8(1)")
    assert ("Art2(4)", r.LEFT_OUT) in limits("Art8(1)")
    graph = source.policy()["policy"]
    assert not any(e["source"] == "Art2(3)" and e["target"].startswith("Art5") for e in graph["edges"])


def test_only_part_of_a_paragraph_listed_is_said_so():
    (x,) = [x for x in r.limits("Art4(2)") if x.source == "Art2(3)"]
    assert x.kind == r.IN_PART


def test_an_express_exception_and_an_own_condition_are_limits():
    assert ("Art7", r.DISAPPLIED) in limits("Art5(1)")
    assert ("Art5(4)", r.OWN) in limits("Art5(4)")
    assert ("Art2(2)", r.WHOLE) in limits("Art5(1)")
    assert ("Art30(1)", r.WHOLE) in limits("Art8(1)")


def test_a_plain_reference_is_not_a_limit():
    assert "Art5(6)" not in {s for s, _ in limits("Art5(1)")}
    assert "Art25(2)" not in {s for s, _ in limits("Art5(1)")}


def test_a_provision_of_another_act_that_does_not_apply_is_no_limit_here():
    assert "Art14(5)" not in {s for s, _ in limits("Art14(1)")}
    assert ("Art14(6)", r.DISAPPLIED) in limits("Art14(1)")


def test_only_one_paragraph_of_an_article_limits_the_others():
    assert ("Art6(3)", r.LEFT_OUT) in limits("Art6(2)")
    assert "Art6(3)" not in {s for s, _ in limits("Art6(1)")}


def test_a_replacement_without_the_usual_words_is_left_to_a_reader():
    assert "Art5(3)" in r.unread("Art5(1)") and "Art7" not in r.unread("Art5(1)")
    assert r.unread("Art8(1)") == []


def test_a_limit_quotes_the_law_and_says_who_decides():
    for clause in source.CLAUSES:
        for x in r.limits(clause):
            assert x.quote in r.flat(r.texts()[x.source])
            assert x.status == "candidate"
    national = {x.source for x in r.limits("Art5(1)") if x.national}
    assert national == {"Art2(5)", "Art2(6)"}


def test_needs_follows_every_step_and_stops_at_a_cycle():
    graph = {"A": ["B"], "B": ["C", "A"], "C": []}
    assert r.closure("A", graph.__getitem__) == ["B", "C"]
    found = r.needs("Art5(1)")
    assert {"Art9(2)", "AnnexII"} <= set(found) and "Art5(1)" not in found
    assert all(r.texts()[u].strip() for u in found)
