"""Score only after inference. A correct abstention is distinct from a supported answer."""
from dataclasses import asdict
import json

from v62.qa import mark
from v62.questions import bank, prompt_row, audit_bank
from .engine import (UNKNOWN, OLD, Plan, fetch, questions, hybrid48, resolve, symbolic,
                     HERE,digest,read_rows,roots,execute,Evidence)
from .policy import decode_reader
from .audit import labels,audit,case_labels
from .caseqa import parse_intent


def load(path):
    return json.loads(path.read_bytes())


def legacy(original):
    archive = load(OLD/"qa.json")["arms"]["graph"]["records"]
    items = bank()
    audit_bank(items)
    rows = []
    for item,saved in zip(items,archive,strict=True):
        require(saved["qid"]==item.qid,"Different questions")
        raw = original[item.qid]
        current = mark(item,"graph",raw)
        packet = prompt_row(item.query,"graph")
        corrected,action = hybrid48(packet,raw)
        hybrid = mark(item,"graph",corrected)
        require(saved["retrieved"]==current["retrieved"],"Old retrieval drift")
        rows.append(dict(id=item.qid,family=item.family,archived=int(saved["grounded"]),
                         raw=int(current["grounded"]),hybrid=int(hybrid["grounded"]),
                         action=action,answer=hybrid["answer"],refs="|".join(hybrid["cited"])))
    return rows


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def evaluate_vi(texts,gold,plans,graph,lookup,split):
    """Raw and hybrid readers are compared on the same graph documents."""
    rows = []
    for qid,text in texts.items():
        item = gold[qid]
        expected = item.evidence
        raw_plan = plans[qid]
        program = Plan.parse(text,raw_plan)
        reject = expected.answer==UNKNOWN
        exact_program = ((raw_plan.get("form")=="unknown") if reject else program==item.plan)
        base = decode_reader(text,raw_plan,"graph",graph[qid])
        guided,action = resolve(text,raw_plan,base)
        if guided.answer!=UNKNOWN:
            # Negative controls on a predicted proof, with no access to the gold annotation.
            supplied = read_rows(fetch(text,program))
            require(execute(roots(text),program,dict(reversed(list(supplied.items()))))==guided,
                    "Order-dependent proof")
            for source in guided.sources:
                partial = {k:v for k,v in supplied.items() if k!=source}
                require(execute(roots(text),program,partial)==Evidence(),"Missing source accepted")
        # This oracle is reported only as a ceiling, never as the natural question result.
        control = symbolic(text,asdict(item.plan))
        for arm,result in (
            ("lookup_llm",decode_reader(text,raw_plan,"lookup",lookup[qid])),
            ("graph_llm",base),("lookup_symbolic",symbolic(text,raw_plan,"lookup")),
            ("graph_symbolic",guided),("oracle",control)):
            p = (None if reject else item.plan) if arm=="oracle" else program
            ids = fetch(text,p,"lookup" if arm.startswith("lookup") else "graph")
            answer = result.answer==expected.answer
            refs = result.sources==expected.sources
            if reject and arm.endswith("symbolic") and not exact_program:
                # Malformed plans do not get credit for refusing an unsupported question.
                answer = False
            missing = not set(expected.sources)<=set(ids)
            rows.append(dict(id=qid,split=split,arm=arm,unsupported=int(reject),
                             plan_ok=int(exact_program) if arm!="oracle" else 1,
                             complete=int(not missing and not reject),correct=int(answer),
                             citations_ok=int(refs and not reject),joint=int(answer and refs),
                             faithful=int(answer and refs and exact_program) if arm.endswith("symbolic") else "",
                             abstain=int(result.answer==UNKNOWN),invalid=int(result.answer=="INVALID"),
                             answer=result.answer,sources="|".join(result.sources),
                             gold=expected.answer,expected_rows="|".join(expected.sources),
                             retrieved="|".join(ids),action=action if arm=="graph_symbolic" else "",
                             drop_checks=len(guided.sources) if arm=="graph_symbolic" else 0))
    return rows


def metrics(rows):
    totals = []
    for split in dict.fromkeys(r["split"] for r in rows):
        for arm in dict.fromkeys(r["arm"] for r in rows):
            group = [r for r in rows if r["split"]==split and r["arm"]==arm]
            supported = [r for r in group if not r["unsupported"]]
            negative = [r for r in group if r["unsupported"]]
            totals.append(dict(split=split,arm=arm,n=len(group),answerable=len(supported),
                        plan=(sum(r["plan_ok"] for r in group) if arm!="lookup_llm" else ""),
                        complete=sum(r["complete"] for r in group),
                        correct=sum(r["correct"] for r in supported),
                        citations=sum(r["citations_ok"] for r in supported),
                        joint=sum(r["joint"] for r in supported),
                        abstain_ok=sum(r["joint"] for r in negative),negative=len(negative),
                        combined=sum(r["joint"] for r in group),
                        faithful=sum(r["faithful"] for r in group) if arm.endswith("symbolic") else "",
                        drop_checks=sum(r["drop_checks"] for r in group),
                        invalid=sum(r["invalid"] for r in group)))
    return totals


def bpic(split,replay,current,live):
    prior = load(OLD/(split+".json"))
    require({k:v for k,v in prior.items() if k!="elapsed_seconds"}==
            {k:v for k,v in replay.items() if k!="elapsed_seconds"},"v6.2 replay drift")
    require(current["decision_digest"]==prior["decision_digest"]
            and current["cohort"]==prior["cohort"],"Different decisions")
    require(live["outputs"]["case"]==current["predictions"],"Different routing")
    m = current["metrics"]
    rows = []
    for i,t in questions("case_vi.txt").items():
        code,goal = case_labels()[i]
        parsed = parse_intent(t,current["predictions"][i])
        rows.append(dict(split=split,id=i,text=t,rule=code,target=goal,
                         predicted=parsed.kind if parsed else "unknown",
                         parsed=int(parsed is not None and (parsed.code,parsed.kind)==(code,goal)),
                         n=current["cohort"]["cases"],match=m[i+"/match"],refs=m[i+"/has_refs"],
                         refs_match=m[i+"/matched_refs"],withheld=m[i+"/withheld"]))
    return rows


def score(files):
    audit()
    live,second,reader = files["runs"],files["plans"],files["reader"]
    for obj in (live,second,reader,files["dev"],files["external"]):
        for name,h in obj["code"].items():
            require(digest(HERE/name)==h,"Stale source "+name)
    out = live["outputs"]
    old = legacy(out["old"])
    vi = questions()
    lock = questions("blind.txt")
    trial = evaluate_vi(vi,labels(),out["parse"],out["graph"],out["lookup"],"pilot")
    new = evaluate_vi(vi,labels(),second["plans"],reader["entries"]["graph"],out["lookup"],"revised")
    held = evaluate_vi(lock,labels("blind_gold.txt"),second["plans"],reader["entries"]["graph"],
                       reader["entries"]["lookup"],"blind")
    rows = trial+new+held
    cases = []
    for split in ("external","dev"):
        cases.extend(bpic(split,files["replay_"+split],files[split],live))
    return old,rows,metrics(rows),cases
