"""Which provision a citation names, to the point, and what it does to it (K3, K4, K6, B3)."""

import hashlib
from pathlib import Path

import pytest

from lawkg import effects, readers, relations, source
from lawkg.citations import EXTERNAL, MISSING, PENDING, RESOLVED, citations, shape
from lawkg.tests import samples
from v10 import references as ref


def only(clause, unit):
    """Without the sentences that take the whole act away, which have a kind of their own."""
    return [x for x in ref.limits(clause) if x.source == unit and x.kind != ref.WHOLE]


@pytest.mark.parametrize(
    "unit, clause, points",
    [
        ("Art2(3)", "Art4(2)", ["(a)", "(b)", "(c)"]),
        ("Art2(5)", "Art10(2)", ["(a)", "(b)", "(c)", "(d)", "(e)", "(f)", "(g)", "(h)", "(l)"]),
        ("Art2(6)", "Art10(2)", ["(a)", "(b)", "(c)", "(d)", "(e)", "(f)", "(g)", "(h)", "(i)", "(l)", "(r)"]),
    ],
)  # fmt: skip
def test_points_on_a_list_of_what_still_applies(unit, clause, points):
    (limit,) = only(clause, unit)
    assert limit.kind == ref.IN_PART and list(limit.points) == points
    assert limit.quote.strip()


def test_the_national_choice_is_kept():
    assert [x.national for x in only("Art10(2)", "Art2(5)")] == [True]
    assert [x.national for x in only("Art4(2)", "Art2(3)")] == [False]


def test_each_sentence_of_a_paragraph_keeps_its_own_effect():
    # The first sentence leans on Article 6(1), and the last leaves only Article 6(1) in force.
    does = [x.effect for x in ref.of("Art6(3)") if x.target == "Art6(1)"]
    assert does == [effects.RELIES, effects.ONLY_THESE]
    assert {"Art2(5)", "Art2(6)"} <= set(ref.needs("Art6(3)"))


def test_search_graph_and_form_read_one_list():
    made = relations.graph(ref.links(), set(ref.texts()))[1]
    edges = {(e.source, e.target) for e in made if e.type == relations.REFERS}
    assert edges == ref.pairs()


def test_a_citation_of_another_act_is_no_edge_inside_this_one():
    outside = [x for x in ref.links() if x.act]
    assert outside and all(x.status == EXTERNAL and not x.inside for x in outside)
    made = relations.graph(outside, set(ref.texts()))
    assert {e.type for e in made[1]} == {relations.OUTSIDE}
    assert not {e.target for e in made[1]} & set(ref.texts())


# --- made-up provisions ----------------------------------------------------------------------

UNITS = {
    "Art2": "", "Art2(1)": "1. One.", "Art2(2)": "2. This Directive shall not apply to gifts.",
    "Art2(2a)": "2a. Two and a half.", "Art3": "Words.", "Art4": "",
    "Art4(1)": "1. The sheet shall state: (a) one; (b) two; (c) three; (d) four.",
}  # fmt: skip
ITEMS = tuple(f"Art4(1)({x})" for x in "abcd")


def nodes():
    units = [
        {"id": u, "label": "Paragraph" if "(" in u else "Article", "props": {"text": t}}
        for u, t in UNITS.items()
    ]
    points = [{"id": i, "label": "Point", "props": {"unit": "Art4(1)"}} for i in ITEMS]
    return units + points


def read(words, home="Art3"):
    return citations(home, words, shape(nodes(), frozenset({"2099/1"})))


def one(words, home="Art3"):
    (c,) = read(words, home)
    return c.target, c.points, c.status


@pytest.mark.parametrize(
    "words, found",
    [
        ("under Article 2(2)", ("Art2(2)", (), RESOLVED)),
        ("under Article 2(2a)", ("Art2(2a)", (), RESOLVED)),
        ("under points (a) to (c) of Article 4(1)", ("Art4(1)", ("(a)", "(b)", "(c)"), RESOLVED)),
        ("under Article 4(1)(b)", ("Art4(1)", ("(b)",), RESOLVED)),
        ("under Article 4(1), points (a) and (d)", ("Art4(1)", ("(a)", "(d)"), RESOLVED)),
        ("under Article 4(9)", ("Art4(9)", (), MISSING)),
        ("under Article 40", ("Art40", (), MISSING)),
    ],
)
def test_the_exact_place_and_never_the_one_around_it(words, found):
    assert one(words) == found


def test_a_point_that_does_not_exist_is_missing():
    assert one("under point (z) of Article 4(1)")[2] == MISSING


def test_relative_words_need_the_home():
    assert one("under paragraph 2", "Art2(1)") == ("Art2(2)", (), RESOLVED)
    told = read("where Article 2(1) applies, only the provisions of that paragraph shall apply")
    assert [(c.target, c.status) for c in told] == [("Art2(1)", RESOLVED), ("Art2(1)", PENDING)]


@pytest.mark.parametrize(
    "words", ["Article 3 of Directive 2005/29/EC", "Article 3 TFEU", "Article 3 thereof"]
)
def test_other_acts_stay_outside(words):
    text = words if "thereof" not in words else "Directive 2005/29/EC, and Article 3 thereof"
    assert all(c.status == EXTERNAL for c in read(text))


@pytest.mark.parametrize(
    "words, effect",
    [
        ("Only Articles 3 and 4(1) shall apply.", effects.ONLY_THESE),
        ("Article 4(1) shall not apply to gifts.", effects.DISAPPLIES),
        ("The sheet shall be given in accordance with Article 4(1).", effects.RELIES),
        ("Notwithstanding Article 4(1), a sheet may be left out.", effects.OVERRIDES),
        ("Notwithstanding Article 2(2), gifts are covered.", effects.RESTORES),
        ("A sheet is due, except in the cases referred to in Article 4(1).", effects.EXCEPT),
        ("Without prejudice to Article 4(1), a copy is due.", effects.BESIDE),
        ("A sheet as defined in Article 4(1) is due.", effects.DEFINES),
        ("For credit agreements referred to in Article 4(1) a copy is due.", effects.CONDITION),
        ("Article 4(1) is one of them.", effects.CITES),
    ],
)
def test_what_a_citation_does(words, effect):
    texts = UNITS | {"Art3": words}
    found = effects.links(texts, shape(nodes(), frozenset({"2099/1"})))
    assert effect in {x.effect for x in found if x.source == "Art3"}


# --- an edition with a real inserted paragraph ------------------------------------------------


def open_law(act):
    data = samples.formex(act)
    return source.using(source.Law(readers.load(data, hashlib.sha256(data).hexdigest()), Path()))


def test_the_same_code_reads_a_law_that_is_not_the_old_one():
    with open_law(samples.ACT):
        assert "Art14(1)" not in ref.texts()
        (limit,) = only("Art4(3)", "Art1(3)")
        assert (limit.kind, limit.points) == (ref.IN_PART, ("(a)", "(c)"))
        assert [x.kind for x in only("Art3", "Art1(3)")] == [ref.LEFT_OUT]
        assert ref.node("Art4(9)") is None
    assert "Art14(1)" in ref.texts()


def test_one_changed_point_changes_only_what_reads_it():
    act = samples.changed("points (a) and (c) of Article 4(3)", "points (a) and (b) of Article 4(3)")
    seen = []
    for a in (samples.ACT, act):
        with open_law(a):
            seen.append({c: [(x.source, x.kind, x.points) for x in ref.limits(c)] for c in ref.texts()})
    assert {c for c in seen[0] if seen[0][c] != seen[1][c]} == {"Art4(3)"}


def test_a_citation_without_a_target_is_a_node_nobody_can_overlook():
    with open_law(samples.changed("Article 4(3) shall", "Article 4(8) shall")):
        kinds = {e.type for e in relations.graph(ref.links(), set(ref.texts()))[1]}
        assert relations.UNRESOLVED in kinds
        assert [x.target for x in ref.unresolved()] == ["Art4(8)"]
