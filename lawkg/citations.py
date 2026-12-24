"""Which provision a citation means: the act, the unit, the points of it, and the place in it.

A citation is read as a chain of places ("points (a) to (h) and (l) of Article 10(2)", "Article 10(3),
first subparagraph, point (e)") and then looked up in the edition that is open. Ranges are filled from the
provisions this edition has, so an inserted 24a lies between 24 and 25. A place that does not exist stays
a citation without a target. It is never moved up to the article around it.

What a citation does to its target is a separate question, see effects.py.
"""

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import NamedTuple

from .document import flat, follows

NUMBER = r"\d+(?!\d)[a-z]?(?![a-z\d/])"
POINT = r"\([a-z]{1,5}\)"
BELOW = rf"(?:\s?\(\d+[a-z]?\))?(?:{POINT})*"
ITEM = rf"{NUMBER}{BELOW}"
MORE = rf"\(\d+[a-z]?\)(?:{POINT})*|(?:{POINT})+"
JOIN = r"(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|to)\s+)"
NOT_TIME = r"(?!\s*(?:calendar|working|business|hours?|days?|weeks?|months?|years?|%|EUR|euros?)\b)"
LIST = rf"(?:{ITEM}|{MORE})(?:{JOIN}(?:{ITEM}|{MORE}){NOT_TIME})*"
WHERE = r"(?:first|second|third|fourth|fifth|sixth|last)\s+(?:and\s+\w+\s+)?(?:subparagraphs?|sentences?|indents?)"
BEFORE = rf"(?:points?\s+{LIST}|(?:the\s+)?{WHERE}|Part\s+[IVX\dA-Z]+)\s+of\s+"
# Taken whole or not at all: ", points (a) and (b) of Article 6" belongs to what follows.
AFTER = rf",\s+(?>points?\s+{LIST}|(?:the\s+)?{WHERE}|paragraphs?\s+{LIST})(?!\s+of\s+(?:[Aa]rticle|[Pp]aragraph|Annex|Part|the\s))"
CITATION = re.compile(
    rf"\b(?P<before>(?:{BEFORE})*)"
    rf"(?:(?:(?P<numbered>paragraphs?\s+{LIST})\s+of\s+)?Annex(?:es)?\s+(?P<annex>[IVX]+\b(?:{JOIN}[IVX]+\b)*)"
    rf"(?P<within>(?:,\s+Part\s+[IVX\dA-Z]+\b)?(?:,\s+points?\s+{LIST})?)"
    rf"|(?:(?P<paragraphs>[Pp]aragraphs?\s+{LIST})\s+of\s+)?(?P<word>Articles?|[Pp]aragraphs?)\s+(?P<list>{LIST})"
    rf"(?P<after>(?:{AFTER})*))"
)
ALONE = re.compile(
    rf"\b[Pp]oints?\s+(?P<list>{LIST})(?:\s+of\s+(?:this|the\s+\w+)\s+(?P<here>subparagraph|paragraph|Article)\b)?"
    r"(?P<back>\s+thereof\b|\s+of\s+that\s+(?:paragraph|Article)\b)?"
)
THAT = re.compile(r"\b(?:in|of|under|by|as|to)\s+that\s+(?P<what>[Pp]aragraph|Article)\b")
PIECE = re.compile(rf"(?P<join>{JOIN})?(?P<item>{ITEM}|{MORE})")
GROUP = re.compile(r"\((\w+)\)")
UNIT = re.compile(r"(Art\d+[a-z]?(?:\(\d+[a-z]?\))?|Annex[IVX]+)(.*)")
ACT = (
    r"(?:the\s+)?(?:(?:Council|Commission|Delegated|Implementing|Framework)\s+)*"
    r"(?:(?:Directive|Decision|Regulation)s?\s+(?:\((?:EU|EC|EEC)[^)]*\)\s*)?(?:No\s+)?(?P<act>\d+/\s?\d+)"
    r"|(?P<treaty>TFEU|TEU|Treaty|Charter)\b)"
)
NAMED = re.compile(rf"\b{ACT}")
OF_ACT = re.compile(rf"\s*(?:,?\s*(?:of|to),?\s+)?{ACT}")
# "Regulation X is amended as follows", "In Article 2 of Directive X the following is inserted": what comes
# after is the text of the other act.
AMENDING = re.compile(
    rf"\b{ACT}[^.;:]{{0,160}}?\b(?:amended as follows|(?:inserted|added|replaced by the following))\s*:"
)
THAT_ACT = re.compile(r",?\s+(?:thereof|of that (?:Directive|Decision|Regulation))\b")
# "Articles 4 and 5 of and Annexes II and III to Directive ..." shares the act as well.
AND = re.compile(r"\s*(?:of|to)?\s*(?:,|and|or|,\s*(?:and|or))\s*")
SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z])")

RESOLVED, MISSING, PENDING, EXTERNAL = "resolved", "missing", "pending", "external"


class Shape(NamedTuple):
    """The provisions one edition has, in the order of the text."""

    units: tuple[str, ...]  # articles, paragraphs, annexes
    items: tuple[str, ...]  # points, by their full path
    deep: bool  # points below the first level are listed too
    own: frozenset[str] = frozenset()  # numbers of the act itself, as "2008/48"


class Citation(NamedTuple):
    source: str
    target: str  # "Art4(2)", "AnnexI"; of `act` when that is given
    act: str  # "" for the act itself
    start: int
    end: int
    part: bool  # only some points or sentences of the provision are named
    points: tuple[str, ...] = ()  # "(a)", "(h)(ii)"
    place: str = ""  # "first sentence"
    status: str = RESOLVED


def article(unit: str) -> str:
    return unit.split("(")[0]


def shape(nodes: Iterable[Mapping], own: Iterable[str] = ()) -> Shape:
    """Of a graph with a node for every point, or of the old file that only lists where points start."""
    units, items, deep = [], {}, False
    for n in nodes:
        if n["label"] in ("Article", "Paragraph", "Annex"):
            units.append(n["id"])
            items |= {f"{n['id']}({label})": None for label in n["props"].get("point_offsets", ())}
        elif n["label"] in ("Point", "Subpoint", "Subsubpoint"):
            items[n["id"]] = None
            deep = True
    return Shape(tuple(units), tuple(items), deep, frozenset(own))


# --- lists and ranges ------------------------------------------------------------------------


def _between(first: str, last: str, beside: Sequence[str]) -> list[str]:
    """The labels after `first` up to `last`: those this edition has, or by counting."""
    if first in beside and last in beside and beside.index(first) < beside.index(last):
        return list(beside[beside.index(first) + 1 : beside.index(last) + 1])
    if first.isdigit() and last.isdigit() and int(first) < int(last):
        return [str(n) for n in range(int(first) + 1, int(last) + 1)]
    if len(first) == len(last) == 1 and first.isalpha() and last.isalpha() and first < last:
        return [chr(c) for c in range(ord(first) + 1, ord(last) + 1)]
    return [last]


def _split(path: str) -> tuple[str, str, str]:
    """("Art2(", "2a", ")") or ("Art", "24a", ""): what comes before the last label, it, and after it."""
    if path.endswith(")"):
        cut = path.rindex("(") + 1
        return path[:cut], path[cut:-1], ")"
    kind = re.match(r"Art|Annex", path)[0]
    return kind, path[len(kind) :], ""


def _through(s: Shape, first: str, last: str) -> list[str]:
    """Full paths after `first` up to `last`, which lie side by side."""
    (head, a, tail), (_, b, _) = _split(first), _split(last)
    form = re.compile(rf"{re.escape(head)}(\w+){re.escape(tail)}")
    beside = [m[1] for x in (*s.units, *s.items) if (m := form.fullmatch(x))]
    return [f"{head}{x}{tail}" for x in _between(a, b, beside)]


def _onward(base: str, last: str, groups: list[str]) -> str:
    """Where "(3)" or "(c)" belongs after "Art2(1)(a)": beside the nearest label of the same form."""
    held = GROUP.findall(last)
    if held and follows(held[-1], groups[0]):
        keep = held[:-1]
    else:
        same = [i for i, g in enumerate(held) if g[0].isdigit() == groups[0][0].isdigit()]
        keep = held[: same[0]] if same else held
    if base and not last:
        return base + "".join(f"({g})" for g in groups)
    whole = article(last or base) + "".join(f"({g})" for g in [*keep, *groups])
    return whole if whole.startswith(base) else base + "".join(f"({g})" for g in groups)


def _paths(s: Shape, base: str, text: str) -> Iterator[str]:
    """Full paths of a list. `base` is "" where the list names articles, as "4(2)(a) to (c), 6 and 9 to
    11" does, and otherwise the unit whose paragraphs or points are listed."""
    last = ""
    for m in PIECE.finditer(text):
        number, groups = re.match(r"\d*[a-z]?", m["item"])[0], GROUP.findall(m["item"])
        if base:
            now = _onward(base, last, [number, *groups] if number else groups)
        elif number:
            now = f"Art{number}" + "".join(f"({g})" for g in groups)
        else:
            now = _onward("", last, groups)
        ranged = (m["join"] or "").strip() == "to" and last and last.count("(") == now.count("(")
        yield from _through(s, last, now) if ranged else [now]
        last = now


def _listed(chain: str) -> str:
    return chain.split(maxsplit=1)[1]


def _narrowed(
    s: Shape, paths: list[str], chain: str, at: int, units: list[str]
) -> tuple[list[str], str, list[str]]:
    """What stands before or after a unit narrows the unit next to it: points, paragraphs, a sentence.
    A paragraph named that way is a unit of its own, a point is not."""
    places = []
    steps = list(re.finditer(rf"(?:points?|paragraphs?)\s+{LIST}|{WHERE}", chain))
    for m in reversed(steps) if at == 0 else steps:  # "point (a) of point 7 of": the nearest one first
        if m[0].startswith(("point", "paragraph")):
            at %= len(paths)
            paths = [*paths[:at], *_paths(s, paths[at], _listed(m[0])), *paths[at + 1 :]]
            units = paths if m[0].startswith("paragraph") else units
        else:
            places.insert(0 if at == 0 else len(places), flat(m[0]))
    return paths, ", ".join(places), units


def _annexes(s: Shape, m: re.Match) -> tuple[list[str], str]:
    labels = re.findall(r"[IVX]+", m["annex"])
    paths = [f"Annex{x}" for x in labels]
    if re.search(r"\sto\s", m["annex"]):
        paths = [paths[0], *_through(s, paths[0], paths[-1])]
    if m["numbered"]:
        paths = list(_paths(s, paths[0], _listed(m["numbered"])))
        return _narrowed(s, paths, m["before"], 0, paths)[:2]
    around = m["before"] + m["within"]
    part = re.search(r"Part\s+([IVX\dA-Z]+)", around)
    points = re.search(rf"points?\s+({LIST})", around)
    if points:
        base = paths[-1] + (f".Part{part[1]}" if part else "")
        paths = [*paths[:-1], *_paths(s, base, points[1])]
    return paths, part[0] if part else ""


def _targets(s: Shape, m: re.Match, home: str) -> tuple[list[str], str, list[str]]:
    """(paths, the sentence or part named, the units the paths start from)"""
    if m["annex"]:
        return *_annexes(s, m), []
    here = article(home) if m["word"].lower().startswith("paragraph") else ""
    paths = list(_paths(s, here, m["list"]))
    if m["paragraphs"]:
        paths = list(_paths(s, paths[0], _listed(m["paragraphs"])))
    paths, late, units = _narrowed(s, paths, m["after"] or "", -1, paths)
    paths, early, units = _narrowed(s, paths, m["before"] or "", 0, units)
    return paths, ", ".join(filter(None, (early, late))), units


# --- one citation for each unit ----------------------------------------------------------------


def _place(s: Shape, path: str) -> tuple[str, str, bool]:
    """(unit, points below it, does this edition have it)"""
    if path in s.units:
        return path, "", True
    if path.startswith("Annex"):
        if "(" in path and "." not in path:
            unit, _, rest = path.partition("(")
            return unit, f"({rest}", unit in s.units and (path in s.items or not s.deep)
        unit, _, rest = path.partition(".")
        return (unit, f".{rest}" if rest else "", unit in s.units and (path in s.items or not s.deep))
    groups = GROUP.findall(path)
    for n in range(len(groups) - 1, -1, -1):
        unit = article(path) + "".join(f"({g})" for g in groups[:n])
        if unit not in s.units:
            continue
        if groups[n][0].isdigit() and any(u.startswith(unit + "(") for u in s.units):
            break  # Article 8(99): a paragraph that is not there
        rest = "".join(f"({g})" for g in groups[n:])
        top = len(groups) > n + 1 and f"{unit}({groups[n]})" in s.items
        return unit, rest, unit + rest in s.items or (top and not s.deep)
    m = UNIT.fullmatch(path)
    return m[1], m[2], False


def _outside(path: str, bases: Iterable[str]) -> tuple[str, str]:
    """(unit, points) of another act, whose shape is not known: "Article 4, point (2)" is not Article 4(2),
    and only the words say so."""
    base = next((b for b in bases if path.startswith(b + "(")), path)
    m = UNIT.fullmatch(base)
    return m[1], m[2] + path[len(base) :]


def _grouped(s: Shape, whole: Citation, paths: Iterable[str], bases: Sequence[str] = ()) -> list[Citation]:
    """One citation for each unit, with all its points. `whole` holds what they share."""
    units: dict[tuple[str, str], list[str]] = {}
    for path in paths:
        if whole.act:
            (unit, rest), status = _outside(path, bases), EXTERNAL
        else:
            unit, rest, there = _place(s, path)
            status = RESOLVED if there else MISSING
        units.setdefault((unit, status), []).append(rest)
    return [
        whole._replace(
            target=unit,
            status=status,
            part=bool(all(rests) or whole.place),
            points=tuple(dict.fromkeys(rests)) if all(rests) else (),
        )
        for (unit, status), rests in units.items()
    ]


def _acts(s: Shape, text: str, found: Sequence[re.Match]) -> list[str]:
    """The other act each citation belongs to, or ""."""
    acts = [""] * len(found)
    names = [(m.start(), (m["act"] or m["treaty"]).replace(" ", "")) for m in NAMED.finditer(text)]
    for i, m in enumerate(found):
        if of := OF_ACT.match(text, m.end()):
            acts[i] = (of["act"] or of["treaty"]).replace(" ", "")
        elif THAT_ACT.match(text, m.end()):
            acts[i] = next((n for at, n in reversed(names) if at < m.start()), "an act not named")
    for i in range(len(found) - 2, -1, -1):
        between = text[found[i].end() : found[i + 1].start()]
        if not acts[i] and acts[i + 1] and AND.fullmatch(between) and found[i]["word"] != "paragraphs":
            acts[i] = acts[i + 1]  # "Article 5a and Article 7 of Decision ..."
    for i, m in enumerate(found):
        if not acts[i] and (into := [x for x in AMENDING.finditer(text) if x.end() <= m.start()]):
            acts[i] = (into[-1]["act"] or into[-1]["treaty"]).replace(" ", "")
    return ["" if a in s.own else a for a in acts]


def citations(home: str, text: str, s: Shape) -> list[Citation]:
    """Every provision named in `text`, which is the text of unit `home`, in the order of the text."""
    text = flat(text)
    found, out = list(CITATION.finditer(text)), []
    for m, act in zip(found, _acts(s, text, found), strict=True):
        paths, place, units = _targets(s, m, home)
        out += _grouped(s, Citation(home, "", act, *m.span(), False, place=place), paths, units)
    out += _alone(home, text, s, out)
    return sorted([*out, *_that(text, out)], key=lambda c: c[3:5])


def _alone(home: str, text: str, s: Shape, known: Sequence[Citation]) -> list[Citation]:
    """ "point (a) of this subparagraph", "point 5": a point of the unit that says it. "Points (a) and (b)
    thereof" are points of the unit named last, which a person has to confirm."""
    out = []
    for m in ALONE.finditer(text):
        if any(c.start <= m.start() < c.end for c in known) or OF_ACT.match(text, m.end()):
            continue
        near = [c for c in known if c.end <= m.start()]  # "In that case, points (a) and (b) of that ..."
        if m["back"] and near:
            last = near[-1]
            paths = list(_paths(s, last.target, m["list"]))
            made = _grouped(s, Citation(home, "", last.act, *m.span(), False), paths, [last.target])
            out += [c._replace(status=PENDING if c.status == RESOLVED else c.status) for c in made]
            continue
        base = article(home) if m["here"] == "Article" else home
        if m["list"].startswith("(") or any(i.startswith(base + "(") for i in s.items):
            out += _grouped(s, Citation(home, "", "", *m.span(), False), _paths(s, base, m["list"]))
    return out


def _that(text: str, found: Sequence[Citation]) -> list[Citation]:
    """ "only the provisions of that paragraph": most likely the last one named. A person has to say."""
    out = []
    for m in THAT.finditer(text):
        start = max([x.end() for x in SENTENCE.finditer(text, 0, m.start())], default=0)
        wanted = "(" if m["what"].lower() == "paragraph" else "Art"
        near = [c for c in found if start <= c.start < m.start() and wanted in c.target]
        if near:
            last = max(near, key=lambda c: c.start)
            status = EXTERNAL if last.act else PENDING
            out.append(last._replace(start=m.start(), end=m.end(), part=False, points=(), status=status))
    return out
