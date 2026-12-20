"""Public policy graph -> constrained citation. Never use annotations in the model input."""
import json
import random
from v69_live.graph import LABELS, packet
from v69_live.transport import encode, sha
from . import MODEL

TASK = """Independently assess each observed loan record using its case_control. The quoted law is background.
For each slot copy root, select one relevant direct concept from policy_graph.mentions (not a relation or title),
report the most specific observable fact, a verdict, and an evidence-based reason of at most 18 words.
Do not compare slots. [position,TRUE] is a passing A. FALSE fails the guard. OPEN is unreadable.
A link requires a passing A strictly before B. With max_days use ONLY within_deadline_ordered_pairs.
For Chain use ONLY adjacent_ordered_pairs. A may serve multiple B. Check ALL triggers.
Precedence: no B or all B linked is satisfied. Any B lacking a passing predecessor violates, even if A is absent.
Response: if a guard is required but A is absent, report MISSING_SOURCE and BASELESS FIRST.
Otherwise each passing A needs a linked B. No enabled A satisfies Response. A FALSE does not trigger it.
Not Response / Not Precedence prohibit any link. Not Co-Existence prohibits both activities regardless of order.
Existence needs at least one passing A. If only unreadable values are observed, report UNKNOWN_VALUE and BASELESS.
For required_clause_facts, zero matching activities AND no populated fields mean NO_DIRECT_FACT and BASELESS.
Return ENTAILED if satisfied, CONTRADICTED if violated, BASELESS if the evidence is insufficient.
Decide from observations, never infer a missing value or an event from a statute. Return only the requested JSON."""

# All alternatives for the relation, regardless of observations. No per-case verdict constraint.
FACTS = {
    "Precedence": ("NO_B","ALL_B_LINKED","B_WITHOUT_LINK","UNKNOWN_VALUE"),
    "Response": ("MISSING_SOURCE","NO_ENABLED_A","ALL_ENABLED_LINKED","A_WITHOUT_LINK","UNKNOWN_VALUE"),
    "Not Response": ("HAS_LINK","NO_LINK"),
    "Not Precedence": ("HAS_LINK","NO_LINK"),
    "Not Co-Existence": ("BOTH_PRESENT","NOT_BOTH"),
    "Existence": ("PASS_EXISTS","NO_PASS","UNKNOWN_VALUE"),
    "clause": ("NO_DIRECT_FACT","HAS_DIRECT_FACT")
}
FACTS["Chain Precedence"] = FACTS["Precedence"]
FACTS["Chain Response"] = FACTS["Response"]


def family(control):
    return "clause" if "required_clause_facts" in control else control["relation"]


def enum(values):
    choices = list(values)
    if not choices or len(set(choices)) != len(choices) or not all(choices):
        raise ValueError("Unresolved graph or option set")
    return {"type":"string","enum":choices}


def schema(fields):
    return {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}


def response_type(ctx):
    graph = ctx["policy_graph"]
    return schema(dict(root=enum([graph["root"]]), concept=enum(graph["mentions"]),
                       fact=enum(FACTS[family(ctx["case_control"])]),
                       verdict=enum(LABELS), reason={"type":"string"}))


def project(triple):
    # Reuse the exact public graph and the v6.9 allowlisted projection, never its response.
    return json.loads(packet(*triple)["messages"][1]["content"])


def build_batch(ids, contexts):
    single = len(ids)==1
    slots = {("" if single else f"x{j}"):n for j,n in enumerate(ids)}
    cases = {k:contexts[n] for k,n in slots.items()}
    options = {k:response_type(v) for k,v in cases.items()}
    fmt = dict(type="json_schema", json_schema=dict(name="evidence", strict=True,
               schema=options[""] if single else schema(options)))
    message = encode(cases[""] if single else cases)
    payload = dict(model=MODEL,temperature=0,reasoning_effort="low",
                   max_completion_tokens=1050 if single else 3500,response_format=fmt,
                   messages=[dict(role="system",content=TASK),dict(role="user",content=message)])
    return dict(rows=ids,slots=slots,payload=payload,sha256=sha(encode(payload).encode()))


def build(inputs):
    cases = {n:project(t) for n,t in enumerate(inputs,1)}
    order = list(range(1,301))
    random.Random(690300).shuffle(order)
    groups = [[i] for i in order[:5]] + [order[i:i+8] for i in range(5,300,8)]
    return [build_batch(g,cases) for g in groups]


def observed(control):
    """Compute an independently checkable statement about the projection, not the gold."""
    fam = family(control)
    if fam=="clause":
        req = control["required_clause_facts"].values()
        return ("HAS_DIRECT_FACT" if any(item["matching_activity_count"] or item["populated_fields"]
                                        for item in req) else "NO_DIRECT_FACT")
    a,b = control["A_observations"],control["B_observations"]
    active = {p for p,g in a if g=="TRUE"}
    missing = {p for p,g in a if g=="OPEN"}
    if fam=="Existence":
        return "PASS_EXISTS" if active else "UNKNOWN_VALUE" if missing else "NO_PASS"
    if fam=="Not Co-Existence":
        return "BOTH_PRESENT" if a and b else "NOT_BOTH"
    def links(pos):
        pairs = {(i,j) for i in pos for j in b if i<j}
        for field in ("within_deadline_ordered_pairs","adjacent_ordered_pairs"):
            if field in control:
                pairs.intersection_update(map(tuple,control[field]))
        return pairs
    valid = links(active)
    if fam.startswith("Not "):
        return "HAS_LINK" if valid else "NO_LINK"
    if fam.endswith("Precedence"):
        if not b:
            return "NO_B"
        gaps = set(b)-{j for _,j in valid}
        if not gaps:
            return "ALL_B_LINKED"
        return "UNKNOWN_VALUE" if gaps <= {j for _,j in links(missing)} else "B_WITHOUT_LINK"
    if fam.endswith("Response"):
        if not a and control["condition_on_A"]:
            return "MISSING_SOURCE"
        if active-{i for i,_ in valid}:
            return "A_WITHOUT_LINK"
        if missing-{i for i,_ in links(missing)}:
            return "UNKNOWN_VALUE"
        return "ALL_ENABLED_LINKED" if active else "NO_ENABLED_A"
    raise ValueError("Unsupported template")


def parse(result):
    keys = {"root","concept","fact","verdict","reason"}
    return (isinstance(result,dict) and set(result)==keys and result["verdict"] in LABELS
            and all(isinstance(v,str) and v.strip() for v in result.values()))


def decisions(ctx, obj, offline):
    """Required gates in sequence. An abstention is a miss and no value is imputed."""
    ok = parse(obj)
    raw = obj["verdict"] if ok else "NO_OUTPUT"
    g = ctx["policy_graph"]
    root = ok and obj["root"]==g["root"]
    concept = ok and obj["concept"] in g["mentions"]
    direct = root and concept
    fact = observed(ctx["case_control"])
    matches = ok and obj["fact"]==fact
    why = ("bad_output" if not ok else "bad_citation" if not direct else
           "disagreement" if raw!=offline else "bad_fact" if not matches else "accepted")
    checked = raw if direct and raw==offline else "NO_OUTPUT"
    return dict(raw=raw,checked=checked,grounded=checked if matches else "NO_OUTPUT",
                root_ok=int(root),concept_ok=int(concept),citation=int(direct),fact_ok=int(matches),
                expected_fact=fact,check=why)
