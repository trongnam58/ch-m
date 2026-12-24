"""Run explicitly. These exercise the PDF prototype only."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_to_candidate as pdf

from lawkg import source
from v10 import references as ref


@pytest.fixture(scope="module")
def candidate():
    return json.loads(json.dumps(pdf.build(pdf.raw_pdf())))


def test_wrong_file_is_refused(tmp_path):
    path = tmp_path / "unrelated.pdf"
    path.write_bytes(b"unrelated")
    with pytest.raises(ValueError):
        pdf.raw_pdf(path)


def test_geometry_does_not_read_the_old_policy(monkeypatch):
    def fail():
        raise AssertionError("Candidate construction consulted the old graph")

    monkeypatch.setattr(source, "policy", fail)
    monkeypatch.setattr(ref, "texts", fail)
    assert (
        len(
            [
                n
                for n in pdf.build(pdf.raw_pdf())["nodes"].values()
                if n["type"] == "Article"
            ]
        )
        == 32
    )


def test_all_old_provisions_match_after_whitespace_normalization(candidate):
    nodes = candidate["nodes"]
    old = ref.texts()
    assert len(old) == 114
    assert {u: n["text"] for u, n in nodes.items() if "text" in n} == {
        u: ref.flat(t) for u, t in old.items()
    }


def test_point_markers_and_definitions(candidate):
    nodes = candidate["nodes"]
    old = source.policy()["policy"]["nodes"]
    markers = {
        n["id"] + "(" + x + ")": pos
        for n in old
        for x, pos in n["props"].get("point_offsets", {}).items()
    }
    assert len(markers) == 127
    assert markers == {u: n["start"] for u, n in nodes.items() if n["type"] == "Point"}
    assert {n["term"] for n in nodes.values() if n["type"] == "Term"} == {
        n["props"]["term"] for n in old if n["label"] == "LegalConcept"
    }
    assert nodes["Art3(f)(i)"]["start"] < nodes["Art3(i)"]["start"]
    assert nodes["Art3(n)(ii)"]["type"] == "Subpoint"


@pytest.mark.parametrize(
    "src,base,expected",
    [
        ("Art2(3)", "Art4(2)", "abc"),
        ("Art2(5)", "Art10(2)", "abcdefghl"),
        ("Art2(6)", "Art10(2)", "abcdefghilr"),
        ("Art5(2)", "Art5(1)", "cdefh"),
        ("Art6(4)", "Art6(1)", "cefh"),
        ("Art10(5)", "Art3", "gi"),
    ],
)
def test_ranges_and_disjoint_point_lists(candidate, src, base, expected):
    found = {
        e["target"]
        for e in candidate["edges"]
        if e["source"] == src
        and e["type"].startswith("CITES")
        and e["target"].startswith(base)
    }
    assert found == {f"{base}({c})" for c in expected}


def test_qualification_and_sentence_selection(candidate):
    edges, nodes = candidate["edges"], candidate["nodes"]
    scope = [
        u
        for u, n in nodes.items()
        if n["type"] == "ScopeList" and n["national_option_cue"]
    ]
    assert {nodes[u]["unit"] for u in scope} == {"Art2(5)", "Art2(6)"}
    assert {e["target"] for e in edges if e["source"].startswith("Art6(3):only:")} == {
        "Art6(1)"
    }
    assert {e["target"] for e in edges if e["source"] == "Art6(3)"} >= {
        "Art2(5)",
        "Art2(6)",
    }
    assert any(u == "Art2(6)" for u, _, _ in candidate["unresolved"])
    assert {
        (e["source"], e["target"], e["selector"])
        for e in edges
        if e["type"] == "CITES_SENTENCE"
    } == {("Art6(5)", "Art6(4)", "first"), ("Art30(2)", "Art18(1)", "second")}


def test_external_references_and_annex(candidate):
    edges = candidate["edges"]
    external = [
        e for e in edges if e["source"] == "Art25(2)" and e["type"].startswith("CITES")
    ]
    assert len(external) == 6
    assert all(e["target"].startswith("external:1999/468:") for e in external)
    assert any(
        e["source"] == "Art5(1)" and e["target"] == "AnnexI.PartII(b)" for e in edges
    )


def test_every_endpoint_exists_and_every_citation_has_a_source(candidate):
    nodes = candidate["nodes"]
    for e in candidate["edges"]:
        assert {e["source"], e["target"]} <= nodes.keys()
        if e["type"].startswith("CITES"):
            assert nodes[e["source"]]["text"][e["start"] : e["end"]] == e["surface"]
    assert candidate["status"] == "candidate"
