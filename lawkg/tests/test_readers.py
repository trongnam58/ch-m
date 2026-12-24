"""One made-up act in three formats, and what each reader must refuse or report."""

import hashlib
import json
import zipfile

import pytest

from lawkg import readers
from lawkg.tests import samples


def load(data):
    return readers.load(data, hashlib.sha256(data).hexdigest())


def units(law):
    return {n["id"]: n["props"]["text"] for n in law["nodes"] if "text" in n["props"]}


def items(law):
    text = units(law)
    return {
        n["id"]: text[n["props"]["unit"]][n["props"]["start"] : n["props"]["end"]]
        for n in law["nodes"]
        if n["label"] in ("Point", "Subpoint", "Subsubpoint")
    }


FILES = {"formex": samples.formex, "xhtml": samples.xhtml, "pdf": samples.pdf}


@pytest.mark.parametrize("media", FILES)
def test_every_format_gives_the_same_units_and_points(media):
    law = load(FILES[media]())
    assert law["document"]["media"] == media
    assert law["document"]["uid"] == "32099L0001@2099-02-01:en"
    assert list(units(law)) == [
        "Art1", "Art1(1)", "Art1(2)", "Art1(3)", "Art2", "Art3", "Art4", "Art4(1)", "Art4(2)", "Art4(3)",
    ]  # fmt: skip
    assert items(law)["Art1(2)(b)"] == "(b) loans free of interest."
    assert items(law)["Art4(3)(b)"] == "(b) the charges: (i) at the start; (ii) at the end;"
    assert items(law)["Art4(3)(b)(ii)"] == "(ii) at the end;"
    assert units(law)["Art4(1)"] == (
        "1. The creditor shall not collect a fee before the credit agreement is signed."
    )
    assert law["unresolved"] == []


@pytest.mark.parametrize("media", FILES)
def test_definitions_become_concepts(media):
    terms = {n["props"]["term"] for n in load(FILES[media]())["nodes"] if n["label"] == "LegalConcept"}
    assert terms == {"consumer", "creditor"}


@pytest.mark.parametrize("media", FILES)
def test_each_unit_and_point_says_where_it_came_from(media):
    law = load(FILES[media]())
    held = [n for n in law["nodes"] if n["label"] in ("Article", "Paragraph", "Point", "Subpoint")]
    assert all(n["props"]["at"] for n in held)
    texts = units(law)
    for n in law["nodes"]:
        for s in n["props"].get("spans", ()):
            assert texts[n["id"]][s["start"] : s["end"]].strip() and s["at"]


def test_a_point_carries_the_opening_words_it_completes():
    law = load(samples.formex())
    node = next(n["props"] for n in law["nodes"] if n["id"] == "Art4(3)(b)(ii)")
    text = units(law)["Art4(3)"]
    assert [text[a:b] for a, b in node["lead"]] == ["3. The fee sheet shall state:", "(b) the charges:"]


def test_a_file_nobody_vouches_for_is_refused_and_its_hash_is_named():
    data = samples.xhtml()
    with pytest.raises(readers.Unsupported, match=hashlib.sha256(data).hexdigest()):
        readers.load(data)
    with pytest.raises(readers.Unsupported):
        readers.load(data, "0" * 64)


def test_a_listed_file_must_say_what_the_list_says(monkeypatch):
    data = samples.xhtml()
    row = {"celex": "32099L0002", "edition": "2099-02-01", "language": "en"}
    monkeypatch.setattr(readers, "known", lambda: {hashlib.sha256(data).hexdigest(): row})
    with pytest.raises(readers.Unsupported, match="32099L0001"):
        readers.load(data)


@pytest.mark.parametrize(
    "data",
    [b"", b"plain words", b"PK\x03\x04 not a zip", b"%PDF-1.4 broken", b"<html><body>a page</body></html>",
     b'<?xml version="1.0"?><ACT><TITLE/></ACT>'],
)  # fmt: skip
def test_a_file_that_is_not_a_law_is_refused(data):
    with pytest.raises(ValueError):
        load(data)


def test_an_entity_in_the_xml_is_not_opened(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET", encoding="utf-8")
    act, about = samples.formex_xml(samples.changed("the rate;", "RATE"))
    head = f'<?xml version="1.0"?><!DOCTYPE ACT [<!ENTITY x SYSTEM "{secret.as_uri()}">]>'
    path = tmp_path / "a.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("0.xml", head + act.replace("RATE", "&x;"))
        z.writestr("1.xml", about)
    try:
        made = json.dumps(load(path.read_bytes()))
    except ValueError:
        return
    assert "SECRET" not in made


def test_words_that_were_repealed_are_left_out_and_named():
    gone = (
        '<?CLG.MDFO ACTIVE.DOC="32100L0009" ACTION="DELETED"?><ARTICLE><TI.ART>Article 5</TI.ART>'
        "<ALINEA>Old words.</ALINEA></ARTICLE><?CLG.MDFC?>"
    )
    law = load(samples.formex(extra=gone))
    assert "Art5" not in units(law)
    assert any("Article 5 was repealed by 32100L0009" in u["why"] for u in law["unresolved"])


def test_an_inserted_paragraph_keeps_its_letter():
    act = samples.ACT[:3] + (
        ("4", "Fees", (("1", "One.", ()), ("2", "Two.", ()), ("2a", "Two and a half.", ()))),
    )
    law = load(samples.formex(act))
    assert units(law)["Art4(2a)"] == "2a. Two and a half."
    assert units(law)["Art4(2)"] == "2. Two."


def test_a_gap_in_the_numbers_is_reported():
    act = samples.ACT[:3] + (("4", "Fees", (("1", "One.", ()), ("3", "Three.", ()))),)
    assert any("does not follow" in u["why"] for u in load(samples.formex(act))["unresolved"])


def test_the_edition_is_part_of_the_name():
    first, second = (load(samples.formex(edition=d))["document"]["uid"] for d in ("20990201", "21000101"))
    assert first != second


QUOTED = {
    "formex": "<ARTICLE><TI.ART>Article 5</TI.ART><ALINEA><P>The following Article is inserted in Directive 93/13/EEC:</P>"
    "<P><QUOT.S><QUOT.START CODE='2018'/><ARTICLE><TI.ART>Article 8a</TI.ART><STI.ART><P>Reports</P></STI.ART><PARAG>"
    "<NO.PARAG>1.</NO.PARAG><ALINEA>Quoted words<NOTE><P>OJ</P></NOTE> .</ALINEA></PARAG></ARTICLE>"
    "<QUOT.END CODE='2019'/></QUOT.S></P></ALINEA></ARTICLE>",
    "xhtml": '<p class="oj-ti-art">Article 5</p><div><p class="oj-normal">The following Article is inserted in Directive '
    '93/13/EEC:</p><p class="oj-ti-art">‘Article 8a</p><p class="oj-sti-art">Reports</p>'
    '<p class="oj-normal">1.   Quoted words.’</p></div>',
}


@pytest.mark.parametrize("media", QUOTED)
def test_an_article_quoted_from_another_act_is_text_of_the_one_that_quotes_it(media):
    """Found on Directive 2011/83/EU: its paragraphs became paragraphs of the amending article."""
    if media == "formex":
        data = samples.formex(extra=QUOTED[media])
    else:
        end = b'<div class="oj-final">'
        data = samples.xhtml().replace(end, QUOTED[media].encode() + end)
    held = units(load(data))
    assert [u for u in held if u.startswith(("Art5", "Art8"))] == ["Art5"]
    assert held["Art5"].replace(" ’", "’") == (
        "The following Article is inserted in Directive 93/13/EEC: ‘Article 8a Reports 1. Quoted words.’"
    )
