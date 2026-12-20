import json
from dataclasses import replace
from itertools import product

import pytest

from research.iciit2027.probe import projection, trace
from v5.graph import CREATE, CREATED, SENT, ACCEPT
from v55.controls import event
from v55.policy import APP, AMOUNT, assess
from . import RULES
from .experiment import decoded, evaluate, paired
from .language import check, prompt, render
from .policy import Grant, Review, explain


def grant(rows):
    return Grant("fixture", "auditor", "audit", True, False, False,
                 frozenset(r["EventID"] for r in rows))


@pytest.mark.parametrize("override",[
    {"role":"admin"}, {"purpose":"reconcile"}, {"assigned":False},
    {"case":"other"}, {"revoked":True}, {"acted":True}, {"acted":None},
    {"assigned":1}, {"revoked":None},
])
def test_closed(override):
    rows = trace("VXL")
    out = explain(rows, "R15", replace(grant(rows), **override))
    assert out == {"kind":"withheld"}
    assert "R15" not in render(out)


def test_r15_exhaustive_real_engine():
    # Oracle known from construction, independent of the path enumerator.
    total = 0
    buckets = {}
    for layout in product("VLOX", repeat=3):
        rows = trace(layout)
        review = Review(rows)
        for mask in range(8):
            showing = projection(rows,mask)
            g = grant(showing)
            out = review.release("R15",g)
            expected = {f"s{i}" for i,k in enumerate(layout) if k=="V" and mask & (1<<i)}
            paths = decoded(out,review.allowed(g))
            assert bool(paths)==bool(expected)
            if paths:
                total += 1
                assert review.index[paths[0][1]].eid in expected
            p1 = review.release("R15",replace(g,role="reviewer",purpose="reconcile"))
            assert (p1["kind"]!="status")==bool(expected)
            if p1["kind"] in {"exact","either"}:
                ids = {review.index[path[1]].eid for path in decoded(p1,review.allowed(g))}
                assert ids & expected
                assert len(ids) == (2 if p1["kind"]=="either" else 1)
            obs = (json.dumps(showing,sort_keys=True),out["status"],bool(expected))
            assert buckets.setdefault(obs,p1)==p1
    assert total==169


def test_twin_scopes():
    a,b = trace("VXL"),trace("XVL")
    g = grant(projection(a,7))
    p1 = replace(g,role="reviewer",purpose="reconcile")
    assert explain(a,"R15",p1) == explain(b,"R15",p1)
    assert explain(a,"R15",p1)["kind"]=="either"
    assert explain(a,"R15",g) != explain(b,"R15",g)
    assert "Ít nhất" in render(explain(a,"R15",p1))
    assert explain(trace("VVV"),"R15",p1)["kind"]=="exists"


def test_call_alternative_and_aggregate():
    rows=[event("app",APP,1),event("offer",CREATE,2),event("created",CREATED,3,"offer"),
          event("mail",SENT,4,"offer"),event("call_1","W_Call after offers",5),
          event("call_2","W_Call after offers",6),event("v","A_Validating",7),
          event("v2","A_Validating",8)]
    result=explain(rows,"R12",grant(rows[:4]+rows[5:]))
    assert result["kind"]=="exact" and len(result["evidence"])==2
    assert explain(rows,"R12",grant(rows[:-1]))["kind"]=="status"
    assert explain(rows,"R12",grant(rows[:3]+rows[4:]))["kind"]=="status"
    assert evaluate(rows)[0] == assess(rows)["decisions"]


def test_hidden_fields_and_untrusted_response():
    rows=[event("app",APP,1,**{AMOUNT:4000}),
          event("secretID",CREATE,2,MonthlyCost=8,OfferedAmount=4000,CreditScore=0),
          event("created",CREATED,3,"secretID"),event("acc",ACCEPT,4,"secretID"),
          event("pending","A_Pending",5)]
    altered=[dict(row) for row in rows]
    del altered[1]["CreditScore"]
    g = grant(rows)
    a = explain(rows,"R17",g)
    assert a["status"]=="UNKNOWN" and a==explain(altered,"R17",g)
    assert not any(x in json.dumps(a) for x in ("secretID","zero_score","proof","4000"))
    assert "secretID" not in json.dumps(prompt("R17",[("UNKNOWN","status")],"graph"))
    with pytest.raises(ValueError):
        prompt("R17",[("UNKNOWN","secretID")],"graph")
    item=dict(state="UNKNOWN",mode="status",source="2",style=1,clause="Art8(1)")
    assert check("R17","UNKNOWN","status",item)["accepted"]
    for change in (dict(style=True),dict(other="secret"),dict(state="SATISFIED"),
                   dict(clause="Art5(1)"),dict(mode="exact"),dict(source="3")):
        assert not check("R17","UNKNOWN","status",item|change)["accepted"]


def test_all_offers_and_nonactivation():
    rows=[event("app",APP,1),event("o1",CREATE,2,MonthlyCost=4,OfferedAmount=500),
          event("o2",CREATE,3,MonthlyCost=3,OfferedAmount=300)]
    assert explain(rows,"R21",grant(rows[:2]))["kind"]=="status"
    assert len(explain(rows,"R21",grant(rows))["evidence"])==2
    assert explain(rows,"R15",grant(rows))["status"]=="INACTIVE"
    for k in RULES:
        result=explain(rows,k,replace(grant(rows),role="operator",purpose="status"))
        assert result["kind"]=="status" and "evidence" not in result
    assert paired([(0,0)],6000) is None
    assert paired([(1,2)]*5,6000)["delta_pp"]==50


def test_isolated_prompt_and_cache():
    from .language import combined, schema
    items = [("R12","UNKNOWN","status"),("R15","SATISFIED","either")]
    for arm in ("graph","lookup","indicator"):
        data=json.loads(combined(items,arm)[1]["content"])
        assert data["queries"][1] == {"label":"SATISFIED","mode":"either","rule":"R15"}
        info=data["rules"]["R15"]
        assert ("clause" in info)==(arm!="indicator")
        assert ("clause_excerpt" in info)==(arm=="graph")
        assert not set(info) & {"case","events","evidence","ref","CreditScore","OfferID"}
    assert schema()["json_schema"]["strict"] is True
    rows = trace("VXL")
    g = grant(rows)
    out=explain(rows,"R15",g)
    bad={"R15/SATISFIED/exact":{"accepted":False,"style":1,"text":"untrusted"}}
    assert render(out,bad)==render(out)
    assert "untrusted" not in render(out,bad)
