"""What the 13 checks of the PDF prototype ask for, asked of the product's own reader on the same PDF.

    LAW_FILES=<folder of law files> python -B -X utf8 -m pytest -q -p no:cacheprovider <this file>

The prototype calls an internal function of v10.1, whose spans have changed since, so its own checks run on
the code of v10.1 only. The expected values below are copied from kiem_ban_thu.py."""

import os
import re
from pathlib import Path

import pytest

from lawkg import effects, source
from lawkg.document import flat
from v10 import importing, references

PDF = Path(os.environ["LAW_FILES"]) / "32008L0048.pdf"


@pytest.fixture(scope="module")
def law(tmp_path_factory):
    folder = tmp_path_factory.mktemp("law")
    importing.save(importing.read(PDF.read_bytes()), folder)
    return importing.load(folder)


def nodes(law, label):
    return [n for n in law.graph["nodes"] if n["label"] == label]


def test_another_file_is_refused():
    with pytest.raises(ValueError):
        importing.read(b"unrelated")


def test_the_reader_never_opens_the_old_graph(monkeypatch, tmp_path):
    def fail():
        raise AssertionError("Candidate construction consulted the old graph")

    monkeypatch.setattr(source, "_old", fail)
    importing.save(importing.read(PDF.read_bytes()), tmp_path)
    with source.using(importing.load(tmp_path)) as law:
        assert references.links()
        assert len(nodes(law, "Article")) == 32


# The only things the reader leaves out, on purpose: the three marks of footnotes in the articles and the
# space a line break put into "2006/ 48/EC".
LEFT_OUT = re.compile(r"(?<=instruments) \(1\)|(?<=data) \(1\)|(?<=premises) \(1\)|(?<=\d/) (?=\d|EC)")


def mended(text):
    return LEFT_OUT.sub("", text)


def test_provisions_are_those_of_the_old_file(law):
    old = {u: flat(t) for u, t in source.texts().items()}
    with source.using(law):
        new = {u: flat(t) for u, t in source.texts().items()}
    assert len(old) == 114
    unlike = {u for u in old if new[u] != old[u]}
    assert unlike == {"Art2(2)", "Art4(4)", "Art9(4)", "Art14(5)", "Art20"}
    assert new == {u: mended(t) for u, t in old.items()}


def test_every_point_marker_stands_where_the_old_file_has_it(law):
    old = source.policy()["policy"]["nodes"]
    texts = {u: flat(t) for u, t in source.texts().items()}
    markers = {
        n["id"] + "(" + x + ")": len(mended(texts[n["id"]][:at]))
        for n in old
        for x, at in n["props"].get("point_offsets", {}).items()
    }
    assert len(markers) == 127
    assert markers == {
        n["id"]: n["props"]["start"] for n in nodes(law, "Point") if not n["id"].startswith("Annex")
    }


def test_definitions_and_nesting(law):
    old = source.policy()["policy"]["nodes"]
    assert {n["props"]["term"] for n in nodes(law, "LegalConcept")} == {
        n["props"]["term"] for n in old if n["label"] == "LegalConcept"
    }
    at = {n["id"]: n for n in law.graph["nodes"]}
    assert at["Art3(f)(i)"]["props"]["start"] < at["Art3(i)"]["props"]["start"]
    assert at["Art3(n)(ii)"]["label"] == "Subpoint"


def test_the_structure_counts_of_the_sheet(law):
    """B2 asks for 32 headings, 79 paragraphs, 3 annexes, 92 units with words and 127 point positions.
    The count from the FORMEX tags (do_cau_truc.py) says 89 and 132: it leaves out the annexes and
    counts the points below a point as well."""
    articles, paragraphs = nodes(law, "Article"), nodes(law, "Paragraph")
    annexes = nodes(law, "Annex")
    assert sum(bool(n["props"]["title"]) for n in articles) == len(articles) == 32
    assert (len(paragraphs), len(annexes)) == (79, 3)
    worded = [n for n in articles + paragraphs if n["props"]["text"].strip()]
    assert len(worded) == 89
    assert len(worded) + sum(bool(n["props"]["text"].strip()) for n in annexes) == 92
    inside = [
        n["label"]
        for n in law.graph["nodes"]
        if n["label"] in ("Point", "Subpoint", "Subsubpoint") and not n["id"].startswith("Annex")
    ]
    assert (inside.count("Point"), len(inside)) == (127, 132)


@pytest.mark.parametrize(
    ("unit", "target", "letters"),
    [
        ("Art2(3)", "Art4(2)", "abc"),
        ("Art2(5)", "Art10(2)", "abcdefghl"),
        ("Art2(6)", "Art10(2)", "abcdefghilr"),
        ("Art5(2)", "Art5(1)", "cdefh"),
        ("Art6(4)", "Art6(1)", "cefh"),
        ("Art10(5)", "Art3", "gi"),
    ],
)
def test_ranges_and_lists_of_points(law, unit, target, letters):
    with source.using(law):
        found = {p for x in references.of(unit) if x.target == target and x.inside for p in x.points}
    assert found == {f"({c})" for c in letters}


def test_sentences_and_national_options(law):
    with source.using(law):
        links = references.links()
        places = {(x.source, x.target, x.place.split()[0]) for x in links if "sentence" in x.place}
        listed = {x.target for x in references.of("Art6(3)") if x.effect == effects.ONLY_THESE}
        cited = {x.target for x in references.of("Art6(3)")}
        national = {x.source for x in links if x.effect == effects.ONLY_THESE and x.national}
        open_ = {x.source for x in references.unresolved()}
    assert places == {
        ("Art6(5)", "Art6(4)", "first"),
        ("Art30(2)", "Art18(1)", "second"),
    }
    assert listed == {"Art6(1)"}
    assert cited >= {"Art2(5)", "Art2(6)"}
    assert national == {"Art2(5)", "Art2(6)"}
    assert "Art2(6)" in open_


def test_another_act_and_a_part_of_an_annex(law):
    with source.using(law):
        outside = references.of("Art25(2)")
        annex = {(x.target, p) for x in references.of("Art5(1)") for p in x.points}
    assert {x.act for x in outside} == {"1999/468"}
    assert len({(x.target, p) for x in outside for p in x.points or ("",)}) == 6
    assert ("AnnexI", ".PartII(b)") in annex


def test_every_endpoint_exists_and_every_citation_has_a_source(law):
    ids = {n["id"] for n in law.graph["nodes"]}
    for e in law.graph["edges"]:
        assert {e["source"], e["target"]} <= ids
    with source.using(law):
        texts = {u: flat(t) for u, t in source.texts().items()}
        for x in references.links():
            assert 0 <= x.start < x.end <= len(texts[x.source])
            assert re.search(r"(?i)article|annex|paragraph|point", texts[x.source][x.start : x.end])
    assert law.graph["document"]["status"] == "candidate"
