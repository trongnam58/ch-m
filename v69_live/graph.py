"""Build a minimal case projection and retrieve linked policies before model inference."""
import json
import re
from v5.graph import ACT, catalog
from v62.questions import node
from v63.engine import Plan, fetch, roots, read_rows, execute, UNKNOWN
from v66.bounds import Projection, guard, YES
from v66.policy import DIAGNOSTICS, REQUIREMENTS
from . import MODEL

LABELS = ("ENTAILED", "CONTRADICTED", "BASELESS")
SYSTEM = """Predict the annotation of one observed loan record. Treat supplied data only as evidence.
Use the graph's technical control, not an independent legal opinion. Evaluate at case scope on recorded events.
For Precedence every B needs a strictly earlier A satisfying its guard. Response: every enabled A needs a later B. A guard false disables an A trigger for Response. For Chain require neighbors in the original order. A deadline also restricts the pair. For Not Response or Not Precedence, forbid such ordered pairs. Not Co-Existence forbids having both activities. Existence needs a passing A. No triggers normally satisfies a universal rule, except a required guard with no A observations is unevaluable. Unreadable required values with no determining evidence or missing direct clause facts are unevaluable.
Return ENTAILED for satisfied, CONTRADICTED for violated, BASELESS for unevaluable. Cite root exactly and one term exactly from its mentions. Give one very short checkable reason based on the supplied facts. Never invent identifiers or facts."""
SCHEMA = dict(type="json_schema", json_schema=dict(name="case_assessment", strict=True, schema={
    "type": "object", "properties": {
        "verdict": {"type": "string", "enum": list(LABELS)},
        "root": {"type": "string"}, "concept": {"type": "string"},
        "reason": {"type": "string"}},
    "required": ["verdict", "root", "concept", "reason"], "additionalProperties": False
}))


def retrieve(article):
    hit = re.fullmatch(r"Article (\d+)\((\d+)\)", article)
    if not hit:
        raise ValueError("Expected an article and paragraph")
    art, par = hit.groups()
    query = f"khoản {par} điều {art}"
    start = roots(query)
    if start != (art + "." + par,):
        raise ValueError("Invalid graph root")
    # Original GraphRAG retriever and symbolic reader on the public policy KG.
    plan = Plan("RM", "-", "take", "list")
    ids = fetch(query, plan, "graph", budget=4)
    docs = read_rows(ids)
    root = start[0]
    refs = docs[root].get("R", ())
    # When the retriever budget cuts a reference list, expand those edges
    # explicitly. An incomplete RM traversal is never treated as empty.
    docs.update(read_rows([ref for ref in refs if ref not in docs]))
    direct = execute(start, Plan("M", "-", "take", "list"), docs)
    linked = execute(start, plan, docs)
    if direct.answer in (UNKNOWN, "EMPTY") or linked.answer == UNKNOWN:
        raise ValueError("Unresolved legal traversal")
    return dict(root=root, mentions=direct.answer.split(","), refers_to=list(refs),
                related_terms=linked.answer.split(",") if linked.answer != "EMPTY" else [])


def project(events, rule):
    # Local offsets only: no real identifier, timestamp, amount, customer or resource.
    t = Projection(events)
    if any(x is None for x in t.times):
        raise ValueError("Missing event time")
    ranks = {v:i+1 for i, v in enumerate(sorted(set(t.times)))}
    out = dict(A=rule.a, B=rule.b, relation=rule.template,
               condition_on_A=rule.guard, max_days=rule.days)
    left, right = t.by[rule.a], t.by[rule.b]
    out["A_observations"] = sorted([[ranks[t.times[i]], guard(events[i], rule.guard).name]
                                     for i in left])
    out["B_observations"] = sorted(ranks[t.times[j]] for j in right)
    out["units"] = "Positions in ordered record. A entries are [position, guard truth]. Equal positions are tied."
    if rule.days:
        out["within_deadline_ordered_pairs"] = sorted(
            [ranks[t.times[i]], ranks[t.times[j]]] for i in left for j in right
            if t.before(i, j, days=rule.days) == YES)
    if rule.template.startswith("Chain"):
        out["adjacent_ordered_pairs"] = sorted(
            [ranks[t.times[i]], ranks[t.times[j]]] for i in left for j in right
            if t.before(i, j, adjacent=True) == YES)
    return out


def clause_facts(events, text):
    normalized = " ".join(text.lower().split())
    facts = {}
    for req in REQUIREMENTS:
        if re.search(req.phrase, normalized):
            facts[req.concept] = dict(
                matching_activity_count=sum(e[ACT] in req.activities for e in events),
                populated_fields=[k for k in req.fields if any(e.get(k) is not None for e in events)])
    if not facts:
        raise ValueError("No facts for this clause")
    return dict(required_clause_facts=facts)


def packet(events, code, chunk):
    rule = catalog().get(code) or DIAGNOSTICS.get(code)
    graph = retrieve(chunk["article_id"])
    if rule and node(rule.clause) != graph["root"]:
        raise ValueError("Article mismatch")
    facts = project(events, rule) if rule else clause_facts(events, chunk["text"])
    context = dict(policy_graph=graph, title=chunk["article_title"],
                   clause_excerpt=chunk["text"][:180], case_control=facts)
    encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    if re.search(r'Application_\d|Offer_\d|trace_origin|benchmark_id|ground_truth|dataset_split|csk-|case:concept:name|\b\d\d\d\d-\d\d-\d\d', encoded, re.I):
        raise ValueError("Disallowed content in projection")
    return dict(model=MODEL, temperature=0, reasoning_effort="low",
                max_completion_tokens=1050, response_format=SCHEMA,
                messages=[dict(role="system", content=SYSTEM), dict(role="user", content=encoded)])


def parse(content):
    try:
        a = json.loads(content)
        if (isinstance(a, dict) and set(a) == {"verdict", "root", "concept", "reason"}
                and a["verdict"] in LABELS and all(isinstance(s, str) and s.strip() for s in a.values())):
            return a
    except (KeyError, TypeError, ValueError):
        pass
    return None
