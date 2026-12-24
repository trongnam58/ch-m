"""From a clause, or from a plain question, to candidates a person can accept or refuse.

find -> draft (lawkg) -> claims the log cannot show -> rules -> other readings, each with a case that
shows it -> exceptions. What a person confirms becomes a check on real cases (lawcheck.py).
The model only ever proposes data. Nothing here changes a rule or an answer of v9.0.
"""

import json
from collections.abc import Container, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from lawkg import capability, effects, extract, graph, grounds, readings, relations, review, source, verify
from lawkg.schema import EdgeType, KGEdge, KGNode, KnowledgeGraph
from v90.core.graph import catalog, key

from . import VERSION, assume, lawcheck, model, proofs, references, rules
from .lawcheck import DOCUMENT

REFUSED = "RefusedNorm"
DRAFTED, HAND = "máy soạn", "nối bằng tay tới một trường của bản ghi"
ONE_OF = "Các quy tắc ở mục 'one of' nối cùng một nghĩa vụ theo cách khác nhau. Có phải đúng cách này không? Chỉ ghi có cho một cách."
EXCEPTION, READS_AS, CANDIDATE, VERIFIED = ("EXCEPTION_TO", "READS_AS", "candidate", "verified")


def draft(client: model.Client, clauses: Sequence[str]) -> dict[str, dict]:
    """Norms and links as lawkg drafts them, then what the linked activities leave unproven."""
    out = {}
    for name in clauses:
        drafted = extract.draft(client, name)
        # A link to just the prerequisite, with no possible trigger, cannot
        # produce a check. Keep the draft in waiting without buying a proof.
        usable = {r.id.rsplit(".Q", 1)[0] for r in compiled({name: drafted})[name]}
        events = {
            i: words
            for norm, body in drafted["norms"].items()
            if norm in usable
            for i, words in readings.event_ids(norm, body).items()
            if drafted["links"].get(i, {}).get("options")
        }
        text = source.clause(name).text
        out[name] = drafted | {"claims": proofs.claims(client, text, events) if events else {}}
    return out


def by_hand() -> list[dict]:
    """Links to a value on a record, which the drafting model is not asked for. Written by a person."""
    return json.loads(Path(__file__).with_name("fields.json").read_text(encoding="utf-8"))


def _linked(clause: str, drafted: Mapping) -> dict | None:
    """The links of the draft, and beside them the ones written by hand for the same words."""
    if drafted["links"] is None:
        return None
    words = {i: t for n, body in drafted["norms"].items() for i, t in readings.event_ids(n, body).items()}
    known = by_hand() if source.of_old_law(clause) else []
    out = {i: dict(x) for i, x in drafted["links"].items()}
    for link in known:
        for i in (i for i in out if link["clause"] == clause and link["words"] in references.flat(words[i])):
            option = {"activities": [link["activity"]], "gap": link["gap"], "field": link["field"]}
            out[i] = {**out[i], "options": [*out[i]["options"], option]}
    return out


def compiled(clauses: Mapping[str, Mapping]) -> dict[str, list[rules.Rule]]:
    """clause -> its rules. A rule that fails an example never gets here."""
    out = {}
    for clause, drafted in clauses.items():
        links = _linked(clause, drafted) or {}
        made = [r for name, norm in drafted["norms"].items() for r in rules.compile_norm(name, norm, links)]
        out[clause] = [r for r in made if not rules.failures(r)]
    return out


def waiting(clauses: Mapping[str, Mapping]) -> dict[str, dict]:
    """norm -> why it gives no rule, and what is still open. A draft nobody can check is not lost."""
    out = {}
    for clause, drafted in clauses.items():
        links, made = (_linked(clause, drafted) or {}, compiled({clause: drafted})[clause])
        for name, norm in drafted["norms"].items():
            if any(r.id.startswith(f"{name}.Q") for r in made):
                continue
            why = rules.refusal(norm) or rules.unlinked(name, norm, links)
            out[name] = {
                "clause": source.cite(clause),
                "quote": norm["quote"],
                "kind": norm["kind"],
                "modality": norm["modality"],
                "why": why or "Mọi cách nối đều dùng một hoạt động cho cả hai sự kiện, hoặc trượt ca thử.",
                "problems": list(norm["problems"]),
            }
    return out


def matches(rule: rules.Rule, clause: str) -> list[str]:
    """Controls of v9.0 that cite the same clause and put the same two events in the same order, within
    the same period. A control with a question the rule could not put stays a check of its own. The
    controls are about Directive 2008/48/EC, so a clause of another act or with other words has none."""
    if not source.of_old_law(clause):
        return []
    return [
        code
        for code, r in rules.catalogue().items()
        if catalog()[code].clause == clause
        and r.op == rule.op
        and not rule.field
        and r.within == rule.within
        and lawcheck.can_ask(code)
        and set(r.trigger) <= set(rule.trigger)
        and len(rule.needed) == 1
        and set(r.needed[0]) <= set(rule.needed[0])
    ]


def _variants(rule: rules.Rule, proposed: Mapping[str, Sequence[assume.Variant] | None]) -> dict:
    """candidate id -> another reading of this rule"""
    known = proposed.get(rule.id)
    return {f"{rule.id}.V{i}": v for i, v in enumerate(assume.variants(rule) if known is None else known, 1)}


def _levels(drafted: Mapping, rule: rules.Rule, words: Mapping[str, str], calls: str) -> tuple[set, dict]:
    """(activities that may not be the step at all, activity -> claims it may leave unproven).

    Each activity answers for itself: that one channel shows every claim says nothing of another.
    """
    replies = {i: r for i in words if (r := drafted.get("claims", {}).get(i))}
    odd, partial = set(), {}
    for i in words if drafted.get("claims") else ():
        role = rule.trigger if i == calls else () if rule.field else [a for g in rule.needed for a in g]
        used = set(role) & {a for o in drafted["links"][i]["options"] for a in o["activities"]}
        if i not in replies:
            # A failed proof request for the trigger is a gap too. Unlike a
            # legacy hand-written draft it explicitly records a failed check.
            if i != calls or i in drafted["claims"]:
                odd |= used
            continue
        support = {k["activity"]: k["support"] for k in replies[i]["links"]}
        # The draft and the claims were asked for separately. Where they disagree, the person decides.
        odd |= {a for a in used if support.get(a) not in (proofs.DIRECT, proofs.PARTIAL)}
        if not replies[i]["unseen"]:  # the reply does not say which claim a partial activity leaves out
            partial |= {a: replies[i]["claims"] for a in used if support.get(a) == proofs.PARTIAL}
    return odd, partial


def _evidence(drafted: Mapping, rule: rules.Rule) -> dict:
    """What the log cannot show of this rule's steps. `claims`: event -> reply of proofs.py. `always`:
    a document is due whichever activity the order rests on."""
    norm = rule.id.rsplit(".", 1)[0]
    words = readings.event_ids(norm, drafted["norms"][norm])
    calls = capability.calling(drafted["norms"][norm], list(words))
    ids = [i for i in words if i != calls]
    replies = {i: r for i in words if (r := drafted.get("claims", {}).get(i))}
    odd, partial = _levels(drafted, rule, words, calls)
    untraced = [words[i] for i in ids if not drafted["links"][i]["options"] and i not in replies]
    unseen = list(dict.fromkeys([*(c for r in replies.values() for c in r["unseen"]), *untraced]))
    told = all(i in replies for i in ids) and not rule.field
    failed = any(i in drafted.get("claims", {}) and i not in replies for i in words)
    always = bool(failed or unseen or (rule.gaps and not told))
    needs = "; ".join(dict.fromkeys(filter(None, (drafted["links"][i]["missing"] for i in ids))))
    document = needs or DOCUMENT if always or odd or partial else ""
    return {
        "document": document,
        "claims": unseen,
        "disputed": sorted(odd),
        "partial": {a: partial[a] for a in sorted(partial)},
        "always": always,
    }


def ask_readings(drafted: Mapping, rule: rules.Rule) -> bool:
    """Defer optional interpretation when the trigger itself is disputed.

    A missing answer falls back to all symbolic variants via _variants.
    The disputed activities and the original proposal stay on the form.
    """
    return set(rule.trigger).isdisjoint(_evidence(drafted, rule)["disputed"])


class Choice(NamedTuple):
    """One duty with several ways to link it to the log, and not exactly one of them approved."""

    id: str  # the norm
    clause: str
    rules: tuple[rules.Rule, ...]  # that nobody refused
    controls: tuple[str, ...]  # of v9.0, that check the same order
    ask: str


def ways(made: Sequence[rules.Rule]) -> dict[str, list[rules.Rule]]:
    """norm -> its rules, where there is more than one. They link the same words to different records, so
    they exclude each other. Two norms of one clause are two duties and never land in one group."""
    out: dict[str, list[rules.Rule]] = {}
    for r in made:
        out.setdefault(r.id.rsplit(".", 1)[0], []).append(r)
    return {n: rs for n, rs in out.items() if len(rs) > 1}


def choices(clauses: Mapping[str, Mapping], signed: Container[str], refused: Container[str]) -> list[Choice]:
    """The duties that wait for a person to pick one way, because none or several are approved."""
    out = []
    for clause, made in compiled(clauses).items():
        for norm, all_ways in ways(made).items():
            left, taken = (
                [r for r in all_ways if r.id not in refused],
                [r.id for r in all_ways if r.id in signed],
            )
            if len(taken) == 1 or not left:
                continue
            now = f"đang duyệt cả {', '.join(taken)}" if taken else "chưa duyệt cách nào"
            ask = (
                f"{len(all_ways)} cách nối của cùng một nghĩa vụ loại trừ nhau, {now}. Chọn đúng một trong: "
                f"{', '.join(r.id for r in left)}."
            )
            controls = tuple(dict.fromkeys(c for r in left for c in matches(r, clause)))
            out.append(Choice(norm, source.cite(clause), tuple(left), controls, ask))
    return out


def checks(
    clauses: Mapping[str, Mapping],
    proposed: Mapping[str, Sequence[assume.Variant] | None],
    signed: Container[str],
    refused: Container[str],
    exclusive: bool = True,
) -> list[lawcheck.Check]:
    """The confirmed rules, ready to judge a case, with every reading nobody refused. Of several ways to
    link one duty exactly one may be confirmed, or else none of them judges anything. `exclusive=False`
    is how v10.1 did it, kept to measure the difference."""
    waits = {r.id for c in choices(clauses, signed, refused) for r in c.rules} if exclusive else set()
    out = []
    for clause, made in compiled(clauses).items():
        for rule in (r for r in made if r.id in signed and r.id not in waits):
            shows = _evidence(clauses[clause], rule)
            known = _variants(rule, proposed)
            left = {n: v for n, v in known.items() if n not in refused}
            no = {v.choice for n, v in known.items() if n in refused and v.axis == assume.CHANNEL}
            pending, claims = (frozenset(n for n in left if n not in signed), tuple(shows["claims"]))
            rest = (left, shows["document"], claims, pending, frozenset(shows["disputed"]))
            more = {"partial": shows["partial"], "always": shows["always"]}
            name = source.cite(clause)
            made = [lawcheck.Check(rule, name, c, *rest, **more) for c in matches(rule, clause) or [None]]
            out += [lawcheck.with_questions(c, no) for c in made]
    return out


def candidates(
    clauses: Mapping[str, Mapping], proposed: Mapping[str, Sequence[assume.Variant] | None] | None = None
) -> dict[str, dict]:
    """id -> what a person decides on. `proposed`: rule -> variants the model found open in the words."""
    out = {}
    for clause, made in compiled(clauses).items():
        # Of a whole imported act only the clauses with a rule are asked about. The graph keeps the rest.
        out |= _exceptions(clause) if made or source.imported() is None else {}
        beside = {r.id: [x.id for x in rs] for rs in ways(made).values() for r in rs}
        for r in made:
            norm = clauses[clause]["norms"][r.id.rsplit(".", 1)[0]]
            out[r.id] = {
                "type": "rule",
                "clause": clause,
                "quote": norm["quote"],
                "rule": json.loads(json.dumps(r._asdict())),
                "link": HAND if r.field else clauses[clause].get("by", DRAFTED),
                "places": grounds.places(norm, _text(clause)),
                "doubts": grounds.doubts(
                    norm, _text(clause), verify.limits(norm["quote"], [norm["condition"]])
                ),
                **{k: x for k, x in _evidence(clauses[clause], r).items() if k != "always"},
                "question": "Quy tắc này có đúng với câu luật được trích không?",
            }
            if r.id in beside:
                out[r.id] |= {"one of": beside[r.id], "question": ONE_OF}
            for name, v in _variants(r, proposed or {}).items():
                out[name] = {
                    "type": "reading",
                    "clause": clause,
                    "of": r.id,
                    "axis": v.axis,
                    "choice": v.choice,
                    "quote": v.words,
                    "why": v.why,
                    "question": f"{v.text}: cách hiểu này có chấp nhận được không?",
                }
    # An approval is worth something for this text of the law and this meaning of a rule only.
    marks = {c: {"law": law_mark(c), "version": VERSION} for c in clauses}
    return {name: x | marks[x["clause"]] for name, x in out.items()}


def _text(clause: str) -> str:
    return source.clause(clause).text


def law_mark(clause: str) -> str:
    """The text an approval was given for. Of the old file that is the whole file. Of an imported act it
    is the clause with everything it depends on: its definitions, what it leans on, and what may switch
    it off. A change elsewhere leaves the approval alone, and a change in any of these ends it."""
    if source.imported() is None:
        return review.text_sha(source.POLICY)
    held = source.clause(clause)
    leans = {x.target for x in references.of(clause) if x.inside and x.effect not in effects.UNUSED}
    return key(
        [
            source.act(),
            source.imported().graph["document"]["language"],
            held.text,
            sorted(held.definitions.items()),
            sorted((u, source.texts()[u]) for u in leans),
            sorted((x.source, x.kind, x.quote, *x.points) for x in references.limits(clause)),
            sorted((u, source.texts()[u]) for u in references.unread(clause)),
        ]
    )


def _exceptions(clause: str) -> dict[str, dict]:
    """A sentence that lists the cases it leaves out gives one candidate for each case."""
    found = [
        (x, point, quote)
        for x in references.limits(clause)
        for point, quote in (references.points(x.quote) if x.kind == references.WHOLE else [("", x.quote)])
    ]
    return {
        f"{clause}.X{i}": {
            "type": "exception",
            "clause": clause,
            "source": x.source,
            "point": point,
            "kind": x.kind,
            "quote": quote,
            "national": x.national,
            "still applies": list(x.points),
            "but": [f"{s}: {q}" for s, q in references.restored(x.source, point)],
            "question": f"Câu này có thể làm {clause} không áp dụng cho một số hợp đồng không?",
        }
        for i, (x, point, quote) in enumerate(found, 1)
    }


def build(
    clauses: Mapping[str, Mapping], found: Mapping[str, Mapping], signed: Mapping[str, Mapping]
) -> KnowledgeGraph:
    """The law with its references as `references.links` reads them, plus every candidate with its status."""
    base = graph.build(clauses)
    edges = [e for e in base.edges if e.type not in relations.TYPES]
    nodes, more = relations.graph(references.links(), set(base.node_index()))
    for name, x in waiting(clauses).items():
        if x["problems"]:  # the others are in the graph already, as norms without a rule
            nodes.append(KGNode(name, REFUSED, {k: x[k] for k in ("quote", "why", "problems")}))
            more.append(KGEdge(name, name.split(".N")[0], EdgeType.GROUNDED_IN))
    for name, x in found.items():
        props = {
            **{k: v for k, v in x.items() if k != "type"},
            "status": VERIFIED if name in signed else CANDIDATE,
        }
        nodes.append(KGNode(name, x["type"].capitalize(), props))
        more.append(KGEdge(name, x["clause"], EdgeType.GROUNDED_IN))
        if x["type"] == "exception":
            more += [
                KGEdge(name, x["source"], "QUOTES"),
                KGEdge(name, x["clause"], EXCEPTION, {"kind": x["kind"]}),
            ]
        if x["type"] == "reading":
            more.append(KGEdge(x["of"], name, READS_AS))
    made = KnowledgeGraph(base.nodes, tuple(edges)).merge(nodes, more)
    if dangling := made.validate():
        raise ValueError(f"Dangling edges: {dangling[:3]}")
    return made


def trusted(whole: KnowledgeGraph) -> KnowledgeGraph:
    """Only the law itself and what a person confirmed."""
    kinds = {"Exception", "Rule", "Reading", "Norm", "LegalEvent", "Evidence", "Actor", REFUSED}
    keep = {n.id for n in whole.nodes if n.label not in kinds or n.props.get("status") == VERIFIED}
    return KnowledgeGraph(
        tuple(n for n in whole.nodes if n.id in keep),
        tuple(e for e in whole.edges if {e.source, e.target} <= keep),
    )


def cited() -> tuple[str, ...]:
    """Every clause a control of v9.0 cites."""
    return tuple(sorted({r.clause for r in catalog().values()} | set(source.CLAUSES)))
