import json
from dataclasses import asdict,replace

import pytest
from v5.graph import CASE
from v61.policy import Review
from v62.questions import bank,prompt_row
from v62.qa import mark
from v62.test_v62 import grant,costs,accepted
from .engine import (Plan,Evidence,UNKNOWN,roots,read_rows,execute,fetch,
                     questions,hybrid48,symbolic,resolve)
from .audit import audit,labels
from .caseqa import ask_case,parse_intent,respond
from .live import public_prompt,sanitize
from .policy import decode_reader
from .planner import decode, prepare, batches
from .confirm import packet


def test_fixed_question_banks():
    assert audit()
    assert len(questions())==48 and len(questions("blind.txt"))==24
    for name in ("blind.txt","vi.txt"):
        texts = questions(name)
        assert set(i for b in batches(texts) for i in b.values())==set(texts)
        for b in batches(texts):
            messages,fmt = prepare({k:texts[i] for k,i in b.items()})
            data = json.loads(messages[1]["content"])
            assert all(set(x)=={"cau","vi_tri"} for x in data.values())
            assert all(i not in messages[1]["content"] for i in b.values())
            assert fmt["json_schema"]["strict"] is True


@pytest.mark.parametrize("name,annotation",[
    ("blind.txt","blind_gold.txt"),("vi.txt","gold.txt")])
def test_replay_is_local_and_citation_complete(name,annotation):
    texts = questions(name)
    for i,item in labels(annotation).items():
        text = texts[i]
        raw = asdict(item.plan)
        result = symbolic(text,raw)
        if len(item.evidence.sources)>4 or item.plan.form=="unknown":
            assert result==Evidence()
            continue
        assert result.answer==item.evidence.answer
        assert result.sources==item.evidence.sources
        rows = read_rows(fetch(text,item.plan))
        assert execute(roots(text),item.plan,dict(reversed(list(rows.items()))))==result
        for source in item.evidence.sources:
            reduced = {k:v for k,v in rows.items() if k!=source}
            assert execute(roots(text),item.plan,reduced)==Evidence()
        for k in set(rows)-set(item.evidence.sources):
            assert execute(roots(text),item.plan,rows|{k:{"M":["fake"]}})==result
        assert resolve(text,raw,result)==(result,"confirmed")
        assert resolve(text,raw,Evidence("fake",result.sources))==(result,"repaired")
        assert resolve(text,raw,Evidence(result.answer,()))==(result,"repaired")


def test_legacy_repairs_and_missing_document():
    for item in bank():
        q = prompt_row(item.query,"graph")
        fixed,action = hybrid48(q,{"answer":"UNKNOWN","cite":""})
        assert action=="repaired" and mark(item,"graph",fixed)["grounded"]
        assert hybrid48(q,fixed)[1]=="confirmed"
        for idx in fixed["cite"]:
            shorter = q|{"rows":{k:v for k,v in q["rows"].items() if k!=idx}}
            assert hybrid48(shorter,fixed)==({"answer":"UNKNOWN","cite":""},"abstain")


@pytest.mark.parametrize("bad",[{"left":"DELETE"},{"left":"RRM"},{"right":"M"},
                                {"join":"both"},{"form":"delete"},{"extra":"go"},{"form":[]},
                                {"left":"-"},{"right":"RM","join":"minus"}])
def test_malformed_plan_is_not_executed(bad):
    assert symbolic("Khoản 1 Điều 12",asdict(Plan("M","-","take","list"))|bad)==Evidence()


def test_entity_and_operand_order():
    assert roots("KHOẢN 5 ĐIỀU 10 và R16")==("10.5","13.1")
    assert roots("khoản 44 Điều 60")==()
    assert roots("R11 R25")==()
    assert roots("R11 R12 R15")==()
    text="khoản 1 Điều 24 và khoản 2 Điều 24"
    p=asdict(Plan("M","M","minus","list"))
    assert symbolic(text,p).answer=="consumer"
    assert symbolic(text,p|{"join":"reverse"}).answer=="EMPTY"
    assert symbolic(text,p|{"join":"reverse","form":"count"}).answer=="0"
    assert symbolic(text,p|{"join":"reverse","right":"R"}).answer==UNKNOWN
    assert decode(text,{"vi_tri_mot":"khai_niem","vi_tri_hai":"khai_niem",
                        "so_sanh":"mot_tru_hai","ket_qua":"liet_ke"})==p


def test_unsupported_and_invalid_outputs():
    assert sanitize("graph",dict(answer="application_synthetic_fixture",cite="3"))=={}
    assert sanitize("graph",dict(answer="consumer",cite="31"))=={}
    assert sanitize("graph",dict(answer="consumer",cite="1",secret="x"))=={}
    assert decode_reader("R17",{},"graph",{}).answer=="INVALID"
    assert sanitize("graph",dict(answer="total,consumer,total",cite="13"))=={
        "answer":"consumer,total","cite":"13"}
    assert parse_intent("R22",{"intent":"exact"}) is None
    assert parse_intent("R20 R21",{"intent":"exact"}) is None


def test_no_gold_or_private_data_in_public_calls():
    text=questions()["N11"]
    p={"N11":asdict(Plan("RR","-","take","list"))}
    for a in ("lookup","graph"):
        msg,_=packet({"u0":("N11",text)},p,a)
        data=json.loads(msg[1]["content"])["u0"]
        assert set(data)=={"starts","rows","text"} and len(data["rows"])==4
        assert json.loads(public_prompt(a,["N11"],p)[0][1]["content"])["N11"]==data
    assert json.loads(public_prompt("parse",["N11"])[0][1]["content"])=={"N11":text}
    with pytest.raises(KeyError):
        public_prompt("case",["arbitrary_private_case"])


def test_local_permissions_and_no_rows_in_response():
    rows = costs()
    g = grant(rows[:-1])
    text="R21"
    def ask(scope,kind):
        return ask_case(rows,scope,text,{"intent":kind})
    assert ask(g,"partial")["answer"] and not ask(g,"exact")["answer"]
    assert ask(grant(rows),"exact")["answer"]
    assert not ask(grant([]),"partial")["answer"]
    for bad in (replace(g,revoked=True),replace(g,acted=True),replace(g,assigned=False),
                replace(g,case="stranger"),replace(g,role="reviewer",purpose="reconcile"),
                replace(g,role="operator",purpose="status")):
        assert ask(bad,"exact")=={"kind":"withheld"}
    assert ask_case(rows+[rows[0]|{CASE:"other"}],g,text,{"intent":"exact"})=={"kind":"withheld"}
    assert "private1" not in json.dumps(ask(g,"partial"))
    assert "MonthlyCost" not in json.dumps(ask(g,"exact"))
    r = Review(rows)
    original = r.release("R21",g)
    changed = original | {"support":original["support"]|{"refs":[]}}
    assert respond(parse_intent("R21",{"intent":"partial"}),changed,r.allowed(g),{})=={"kind":"withheld"}
    assert ask(g,"unknown")=={"kind":"withheld"}


def test_unknown_credit_clue_does_not_disclose_score():
    rows=accepted()
    rows[1]["CreditScore"]=0
    outcome=ask_case(rows,grant(rows),"R17",{"intent":"diagnostic"})
    assert outcome["answer"] and "CreditScore" not in json.dumps(outcome)


def test_new_evaluation_is_strict_even_when_answer_is_empty():
    from .scores import evaluate_vi
    gs = labels("blind_gold.txt")
    for qid in ("T05","T19","T23"):
        text = questions("blind.txt")[qid]
        raw = {qid:asdict(gs[qid].plan)}
        answers = {qid:{"answer":"UNKNOWN","cite":""}}
        rows = evaluate_vi({qid:text},{qid:gs[qid]},raw,answers,answers,"fixture")
        chosen = next(t for t in rows if t["arm"]=="graph_symbolic")
        assert chosen["joint"]==int(qid!="T19")
        assert chosen["answer"]==("EMPTY" if qid=="T05" else "UNKNOWN")
        if qid=="T05":
            assert not any(t["joint"] for t in rows if t["arm"].endswith("_llm"))


def test_recompute_published_results_locally():
    from .report import DEST,archived,render
    report,files = render(archived(DEST))
    assert report==(DEST/"REPORT.md").read_text(encoding="utf8")
    assert len(files["legacy.csv"])==48
    assert len(files["questions.csv"])==72
    assert len(files["bpic.csv"])==24
