"""A small directive that does not exist, written out in each format a reader takes.

Every word is made up for the tests. One list of articles gives the three files, so a test can compare the
readers with each other and change one point or one word of the law without touching anything else.
"""

import io
import re
import zipfile
from html import escape

import pymupdf

# article number, title, paragraphs. A paragraph is (number or "", words, points) and a point is
# (mark, words) or (mark, words, points).
ACT = (
    ("1", "Scope", (
        ("1", "This Directive shall apply to credit agreements.", ()),
        ("2", "This Directive shall not apply to the following:",
         (("(a)", "gifts;"), ("(b)", "loans free of interest."))),
        ("3", "In the case of loans to staff, only Article 1, Article 2 and points (a) and (c) of Article 4(3) shall apply.", ()),
    )),
    ("2", "Definitions", (
        ("", "For the purposes of this Directive the following definitions shall apply:",
         (("(a)", "‘consumer’ means a natural person who borrows;"),
          ("(b)", "‘creditor’ means a person who grants credit."))),
    )),
    ("3", "Information", (
        ("", "Before the consumer is bound by the credit agreement, the creditor shall provide the consumer with the fee sheet.", ()),
    )),
    ("4", "Fees", (
        ("1", "The creditor shall not collect a fee before the credit agreement is signed.", ()),
        ("2", "The creditor shall repay the deposit within 14 days of the withdrawal by the consumer.", ()),
        ("3", "The fee sheet shall state:",
         (("(a)", "the rate;"),
          ("(b)", "the charges:", (("(i)", "at the start;"), ("(ii)", "at the end;"))),
          ("(c)", "the term."))),
    )),
)  # fmt: skip


def changed(old: str, new: str, act=ACT):
    """The act with one piece of text replaced. It must stand there exactly once."""

    def walk(x):
        return x.replace(old, new) if isinstance(x, str) else tuple(walk(y) for y in x)

    assert str(act).count(old) == 1, old
    return walk(act)


# --- FORMEX -----------------------------------------------------------------------------------


def _np(mark, words, points=()):
    return f"<ITEM><NP><NO.P>{mark}</NO.P><TXT>{escape(words)}</TXT>{_list(points)}</NP></ITEM>"


def _list(points):
    return f"<P><LIST>{''.join(_np(*p) for p in points)}</LIST></P>" if points else ""


def formex_xml(act=ACT, edition="20990201", extra=""):
    body = ""
    for number, title, paragraphs in act:
        body += f"<ARTICLE><TI.ART>Article {number}</TI.ART><STI.ART><P>{title}</P></STI.ART>"
        for n, words, points in paragraphs:
            inside = f"<ALINEA><P>{escape(words)}</P>{_list(points)}</ALINEA>"
            body += f"<PARAG><NO.PARAG>{n}.</NO.PARAG>{inside}</PARAG>" if n else inside
        body += "</ARTICLE>"
    return (
        (
            f"<ACT><BIB.INSTANCE><NO.DOC><NO.CURRENT>1</NO.CURRENT><YEAR>2099</YEAR></NO.DOC></BIB.INSTANCE>"
            f"<ENACTING.TERMS>{body}{extra}</ENACTING.TERMS></ACT>"
        ),
        (
            f'<DOC><PUBLICATION.REF><DATE ISO="{edition}"/><LG.OJ>EN</LG.OJ></PUBLICATION.REF>'
            "<LEGAL.VALUE>DIR</LEGAL.VALUE></DOC>"
        ),
    )


def formex(act=ACT, edition="20990201", extra=""):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for i, text in enumerate(formex_xml(act, edition, extra)):
            z.writestr(zipfile.ZipInfo(f"{i}.xml"), '<?xml version="1.0" encoding="UTF-8"?>' + text)
    return out.getvalue()


# --- XHTML ------------------------------------------------------------------------------------


def _rows(points):
    return "".join(
        f'<table><tbody><tr><td><p class="oj-normal">{p[0]}</p></td><td><p class="oj-normal">{escape(p[1])}</p>'
        f"{_rows(p[2]) if len(p) > 2 else ''}</td></tr></tbody></table>"
        for p in points
    )


def xhtml(act=ACT):
    body = '<p class="oj-hd-date">1.2.2099</p><p>EN</p><p class="oj-doc-ti">DIRECTIVE 2099/1/EU</p>'
    for number, title, paragraphs in act:
        body += f'<p class="oj-ti-art">Article {number}</p><p class="oj-sti-art">{title}</p>'
        for n, words, points in paragraphs:
            body += (
                f'<div><p class="oj-normal">{n + ".   " if n else ""}{escape(words)}</p>{_rows(points)}</div>'
            )
    end = '<div class="oj-final"><p>Done at Hanoi</p></div>'
    return f"<html><head><meta charset='utf-8'/></head><body>{body}{end}</body></html>".encode()


# --- PDF --------------------------------------------------------------------------------------


def pdf(act=ACT):
    doc = pymupdf.open()
    state = {"y": 40.0, "page": doc.new_page()}

    def put(words, font="helv", size=9.0):
        if state["y"] > 760:
            state.update(y=40.0, page=doc.new_page())
        text = words.replace("‘", "'").replace("’", "'")
        lines = re.findall(r".{1,90}(?:\s|$)", text)
        state["page"].insert_text((60, state["y"]), [x.strip() for x in lines], fontname=font, fontsize=size)
        state["y"] += 14 * len(lines) + 16

    def points(items):
        for p in items:
            put(f"{p[0]} {p[1]}")
            points(p[2] if len(p) > 2 else ())

    put("1.2.2099 EN Official Journal of the European Union L 1/1")
    put("DIRECTIVE 2099/1/EU of the European Parliament and of the Council", "hebo")
    for number, title, paragraphs in act:
        put(f"Article {number}", "heit")
        put(title, "hebo")
        for n, words, items in paragraphs:
            put(f"{n}. {words}" if n else words)
            points(items)
    return doc.tobytes()
