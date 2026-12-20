import json
from dataclasses import replace
from itertools import combinations

import pytest

from v5.graph import CASE, LIFE, CREATE, CREATED, ACCEPT, PENDING, SENT
from v55.controls import event
from v55.policy import APP, AMOUNT
from v60 import RULES, language
from v60.policy import Grant, explain as old
from .policy import CALL, VALIDATE, Review, explain
from .verify import verified
from .render import render
from .language import NAMES, prepare
from .slots import prepare_slots, decode
from .routing import choose_pairs, route


def grant(rows):
    return Grant("fixture","auditor","audit",True,False,False,
                 frozenset(row["EventID"] for row in rows))


def loan():
    return [event("private_app",APP,1,**{AMOUNT:40444}),
            event("private_offer",CREATE,2,MonthlyCost=100,OfferedAmount=40444,CreditScore=0),
            event("private_created",CREATED,3,"private_offer"),
            event("private_accept",ACCEPT,4,"private_offer"),event("p",PENDING,5)]


def test_r17_hide_credit_and_missing_link():
    rows = loan()
    g = grant(rows)
    packet = explain(rows,"R17",g)
    alternate = loan()
    del alternate[1]["CreditScore"]
    assert packet == explain(alternate,"R17",g)
    assert packet["support"]["fact"] == "check_file"
    assert verified(packet, Review(rows).allowed(g))
    for token in ("private_", "40444", "CreditScore", "zero_score", "OfferID", "uid"):
        assert token not in json.dumps(packet) + render(packet)
    assert "support" not in explain(rows,"R17",grant(rows[2:]))
    assert "support" not in explain(rows,"R17",grant(rows[:3]+rows[4:]))
    other = event("other",CREATE,1,CreditScore=600,OfferedAmount=200,MonthlyCost=5)
    assert explain([other]+rows,"R17",g) == packet
    all_rows = [other]+rows
    assert explain(all_rows,"R17",grant(all_rows))["support"]["fact"] == "compare_links"


def test_r20_missing_without_financial_data():
    rows = [event("hidden",APP,1,**{AMOUNT:0})]
    g = grant(rows)
    out = explain(rows,"R20",g)
    assert out["support"]["fact"] == "application_record"
    assert "hidden" not in render(out)
    assert "support" not in explain(rows,"R20",grant([]))
    assert explain(loan(),"R20",grant(loan())) == old(loan(),"R20",grant(loan()))


def test_r21_never_promote_fragment():
    rows = loan() + [event("other",CREATE,6,MonthlyCost=2,OfferedAmount=1500)]
    g = grant(rows[:-1])
    out = explain(rows,"R21",g)
    assert out["kind"]=="status" and out["support"]["scope"]=="partial"
    assert "evidence" not in out and "một phần" in render(out)
    assert language.KINDS["status"] not in render(out)
    assert "support" not in explain(rows,"R21",grant([]))
    assert explain(rows,"R21",grant(rows))["kind"]=="exact"
    view = Review(rows).allowed(g)
    assert verified(out,view)
    for bad in ({"scope":"diagnostic"},{"fact":"application_record"},
                {"refs":[{"ref":"E999","activity":CREATE}]},{"extra":42},
                {"refs":[{"ref":"E2","activity":CREATE,"amount":3}]}):
        assert not verified(out|{"support":out["support"]|bad},view)


@pytest.mark.parametrize("life",["start","schedule","suspend","resume","ate_abort"])
def test_r12_no_promotion_of_phase(life):
    rows = [event("app",APP,1),event("o",CREATE,2),event("c",CREATED,3,"o"),
            event("s",SENT,4,"o"),event("call",CALL,5,**{LIFE:life}),event("v",VALIDATE,7)]
    packet = explain(rows,"R12",grant(rows))
    assert packet["status"] == "UNKNOWN" and packet["support"]["fact"]=="call_lifecycle"
    assert packet["support"]["scope"]=="diagnostic"
    with_done = rows[:-1] + [event("done",CALL,6),rows[-1]]
    assert explain(with_done,"R12",grant(with_done))["kind"] == "exact"
    limited = explain(with_done,"R12",grant(rows))
    assert limited["support"]["fact"]=="dispatch_window"
    assert limited["support"]["scope"]=="partial"
    assert explain(with_done,"R12",grant(with_done[-2:]))["support"]["fact"]=="call_pair"
    assert "support" not in explain(rows,"R12",grant(rows[:-1]))


@pytest.mark.parametrize("code",RULES)
def test_no_extra_rights(code):
    rows = loan()
    g = grant(rows)
    for other in (replace(g,role="operator",purpose="status"),
                  replace(g,role="reviewer",purpose="reconcile"),
                  replace(g,revoked=True),replace(g,assigned=False),replace(g,acted=True),
                  replace(g,case="another")):
        assert explain(rows,code,other)==old(rows,code,other)
    assert explain(rows+[rows[0]|{CASE:"alien"}],code,g)=={"kind":"withheld"}


def test_slots_preserve_all_choices_and_fail_closed():
    batch = [("R17","UNKNOWN","status"),("R20","UNKNOWN","status")]
    assert prepare(batch,"v60_graph")== (language.combined(batch,"graph"),language.schema())
    for arm in ("graph","graph_rotate","graph_reverse","lookup"):
        messages,fmt,slots = prepare_slots(batch,arm)
        choices=fmt["json_schema"]["schema"]["$defs"]["choice"]["properties"]
        assert set(choices["source"]["enum"]) == set(NAMES)
        assert len(choices["clause"]["enum"])==4
        public = json.loads(messages[1]["content"])
        assert list(public["checklists"])==choices["source"]["enum"]
        assert all("source" not in q for q in public["queries"].values())
        assert ("activities" in public["rules"]["R17"]) == (arm!="lookup")
        def item(name):
            return dict(state="UNKNOWN",mode="status",style=0,source=name,clause="Art8(1)")
        reply = {"q02":item(NAMES[3]), "q01":item(NAMES[2])}
        assert all(e["accepted"] for e in decode(batch,arm,slots,reply).values())
        reply["q02"]["source"]=NAMES[2]
        assert sum(e["accepted"] for e in decode(batch,arm,slots,reply).values())==1
        del reply["q02"]
        assert not any(e["accepted"] for e in decode(batch,arm,slots,reply).values())
    with pytest.raises(ValueError):
        prepare_slots([("R20","UNKNOWN","private_offer")],"graph")


def test_capacity_and_no_merged_views():
    low,mid,high = (7,(0,0),(0,0)),(5,(0,1),(1,0)),(6,(1,1),(0,0))
    pairs = [(low,high),(low,mid),(mid,low),(mid,high),(high,mid)]
    for n in range(6):
        pick = choose_pairs(pairs,n,"proof")
        def utility(selected):
            return tuple(sum(sum(p[i in selected][k]) for i,p in enumerate(pairs)) for k in (1,2))
        assert sum(pick)==n
        assert utility([i for i,v in enumerate(pick) if v])==max(
            utility(s) for s in combinations(range(len(pairs)),n))
    rows = loan()+[event("other",CREATE,6,MonthlyCost=40,OfferedAmount=2000)]
    r,a,b = Review(rows),grant(rows[:-1]),grant(rows[-1:])
    for n in (0,1):
        [(chosen,packets)] = route([(r,a,b)],n)
        assert chosen==n and packets[-1]["kind"]=="status"
        assert packets==[r.release(k,(a,b)[n]) for k in RULES]
    with pytest.raises(ValueError):
        route([(r,a,replace(b,revoked=True))],1)
