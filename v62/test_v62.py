import json
from dataclasses import replace
from itertools import combinations, product

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from v5.graph import CASE, CREATE, CREATED, SENT, ACCEPT, PENDING
from v55.controls import event
from v55.policy import APP, AMOUNT
from v60 import RULES
from v60.policy import Grant
from v61.policy import CALL, VALIDATE, Review
from .allocation import plan, simulate_pool
from .attest import explain, open_session, release, verify, render
from .proof import covers, obligations, check_paths
from .qa import mark, prepare
from .questions import audit_bank, bank, retrieve, prompt_row


def grant(rows):
    return Grant("fixture","auditor","audit",True,False,False,
                 frozenset(r["EventID"] for r in rows))


def sample():
    return [event("app",APP,1,**{AMOUNT:44002}),
            event("private1",CREATE,2,MonthlyCost=301,OfferedAmount=44002,CreditScore=610),
            event("creation",CREATED,3,"private1"),event("hidden_mail",SENT,4,"private1"),
            event("hidden_call",CALL,5),event("validation",VALIDATE,6),
            event("canceled","A_Cancelled",7)]


def accepted():
    return sample()[:4]+[event("approval",ACCEPT,5,"private1"),event("pending",PENDING,6)]


def costs():
    return sample()[:4]+[event("private2",CREATE,6,MonthlyCost=20,OfferedAmount=3401)]


@pytest.mark.parametrize("make,code,visible",[
    (sample,"R12",[0,5]),(sample,"R15",[6]),(accepted,"R17",[5]),(costs,"R21",[1])])
def test_attestation_binding(make,code,visible):
    rows = make()
    r = Review(rows)
    g = grant([rows[i] for i in visible])
    signing = Ed25519PrivateKey.generate()
    s = open_session(r,g,"auditor",code,authorized=True)
    base = r.release(code,g)
    p = release(r,code,g,"auditor",s,signing)
    assert p["kind"]=="status" and base=={k:v for k,v in p.items() if k!="attestation"}
    assert "attestation" in p
    view = r.allowed(g)
    def valid(packet=p,session=s,viewer=g,subject="auditor",revision=r.graph.revision):
        return verify(packet,view,viewer,subject,session,revision,signing.public_key())
    assert valid()
    assert not valid(session=replace(s,expires=0))
    assert not valid(subject="other") and not valid(revision="stale")
    assert not valid(viewer=replace(g,revoked=True))
    assert not valid(session=open_session(r,g,"auditor",code,authorized=True))
    assert not verify(p,view,g,"auditor",s,r.graph.revision,Ed25519PrivateKey.generate().public_key())
    for change in ({"predicates":[]},{"signature":"xx"},{"anchors":[]},{"rule":"R99"},
                   {"extra":"untrusted"}):
        assert not valid(p|{"attestation":p["attestation"]|change})
    assert release(r,code,g,"auditor",None,signing)==base
    assert explain(rows,code,g,"auditor",signing)==(base,None)
    text = render(p,view,g,"auditor",s,r.graph.revision,signing.public_key())
    assert "chữ ký" in text
    for token in ("private1","private2","hidden_mail","hidden_call","44002",r.graph.revision):
        assert token not in json.dumps(p)+text


def test_unknown_and_empty_scope():
    signing = Ed25519PrivateKey.generate()
    rows = costs()
    g = grant([])
    assert "attestation" not in explain(rows,"R21",g,"A",signing,authorized=True)[0]
    r = accepted()
    r[1]["CreditScore"]=0
    packet,_ = explain(r,"R17",grant(r[-1:]),"A",signing,authorized=True)
    assert packet["status"]=="UNKNOWN" and "attestation" not in packet
    assert explain(rows+[rows[0]|{CASE:"other"}],"R21",g,"A",signing,authorized=True)[0]=={
        "kind":"withheld"}
    for bad in (replace(g,revoked=True),replace(g,acted=True),replace(g,assigned=False),
                replace(g,role="operator",purpose="status")):
        assert open_session(Review(rows),bad,"A","R21",authorized=True) is None
        with pytest.raises(ValueError):
            plan(Review(rows).graph,bad,g.events,{})


@pytest.mark.parametrize("make",[sample,accepted,costs])
def test_independent_upper_bound(make):
    rows = make()
    r = Review(rows)
    proofs = obligations(r)
    for mask in product((0,1),repeat=len(rows)):
        g = grant([x for x,m in zip(rows,mask) if m])
        for c in RULES:
            out = r.release(c,g)
            assert covers(proofs.get(c),g.events)==(out["kind"]=="exact")
            if out["kind"]=="exact":
                assert check_paths(out,r.allowed(g),proofs[c])
                assert not check_paths(out|{"evidence":[]},r.allowed(g),proofs[c])


def test_allocation_bruteforce():
    rows = sample()+[event("other",CREATE,8,MonthlyCost=12,OfferedAmount=500),
                     event("call2",CALL,9)]
    r = Review(rows)
    proofs = obligations(r)
    offs = [rows[i]["EventID"] for i in (1,2,3,7)]
    calls = ["hidden_call","call2"]
    fixed = frozenset(["app","validation","canceled"])
    def winners(ids):
        return {k for k,v in proofs.items() if covers(v,ids)}
    for i,j in product(range(5),range(3)):
        choices = [fixed|set(a)|set(b) for a,b in product(combinations(offs,i),combinations(calls,j))]
        for old in choices:
            g = replace(grant(rows),events=old)
            assert simulate_pool(r.graph,g,0)==old
            assert plan(r.graph,g,old,proofs)==g
            pool = simulate_pool(r.graph,g,100)
            chosen = plan(r.graph,g,pool,proofs).events
            assert chosen in choices and winners(old)<=winners(chosen)
            best = max((len(winners(t)),-len(t-old)) for t in choices if winners(old)<=winners(t))
            assert (len(winners(chosen)),-len(chosen-old))==best
    with pytest.raises(ValueError):
        plan(r.graph,grant(rows),grant(rows).events|{"foreign"},proofs)


def test_bank_blindness_and_scoring():
    items = bank()
    audit_bank(items)
    for item in items:
        for arm in ("lookup","expand","graph"):
            ids = retrieve(item.query,arm)
            assert len(set(ids))==4
            assert set(item.query.roots)<=set(ids)
            assert set(prompt_row(item.query,arm))=={"walk","options","rows"}
            altered = replace(item,answer="FAKE",support=frozenset(["fake"]))
            assert prepare({"Q":item.query},arm)==prepare({"Q":altered.query},arm)
            answer = ("NONE" if item.answer=="NONE" else
                      "ABC"[item.query.choices.index(item.answer)])
            cite = "".join(str(j) for j,d in enumerate(ids,1) if d in item.support)
            record = mark(item,arm,dict(answer=answer,cite=cite))
            assert record["grounded"]==record["complete"]
            assert not mark(item,arm,dict(answer=answer,cite=""))["grounded"]
            assert not mark(item,arm,dict(answer=answer,cite=cite,other="x"))["valid"]
            assert not mark(item,arm,None)["grounded"]
    with pytest.raises(ValueError):
        audit_bank([replace(items[0],answer="fake")]+items[1:])


def test_reader_only_uses_provided_documents():
    from .reader import answer
    for item in bank():
        for arm in ("lookup","expand","graph"):
            question = prompt_row(item.query,arm)
            output = answer(question)
            scores = mark(item,arm,output)
            assert scores["grounded"]==scores["complete"]
            assert scores["complete"] or scores["appropriate_abstention"]
            if arm=="graph":
                for digit in output["cite"]:
                    fewer = {k:v for k,v in question["rows"].items() if k!=digit}
                    assert answer(question|{"rows":fewer})["answer"]=="UNKNOWN"


def test_service_does_not_self_authorize():
    from .service import direct
    rows = costs()
    g = grant(rows[:-1])
    assert direct(rows,g)[-1]["kind"]=="status"
    assert direct(rows,g,approved_pool=g.events)==direct(rows,g)
    assert direct(rows,g,approved_pool=grant(rows).events)[-1]["kind"]=="exact"
    assert direct(rows,replace(g,revoked=True),approved_pool=grant(rows).events)=={"kind":"withheld"}
    assert direct(rows+[rows[0]|{CASE:"other"}],g)=={"kind":"withheld"}
    with pytest.raises(ValueError):
        direct(rows,g,approved_pool=grant(rows).events|{"unknown"})


def test_scope_projection_agrees_with_review():
    import pandas as pd
    from v5.graph import ACT,LIFE
    from v60.experiment import assignment
    from .scope import projection
    from .allocation import greedy
    for rows in (sample(), accepted(), costs()):
        frame = pd.DataFrame(rows)
        columns = [CASE,"EventID",ACT,LIFE,"OfferID"]
        index = projection("fixture",frame[columns].itertuples(index=False,name=None))
        graph = Review(rows).graph
        for pct in (0,25,50,75,100):
            a,b = assignment(index),assignment(graph)
            assert a==b
            assert greedy(index,a,simulate_pool(index,a,pct))==greedy(
                graph,b,simulate_pool(graph,b,pct))


def test_archived_results_without_raw_log():
    from .report import load,comparison,qa_section
    from v5.graph import ROOT
    folder = ROOT/"research/iciit2027/v62"
    for split in ("dev","external"):
        _,rows = comparison(load(folder/(split+".json")),split)
        assert rows[-1]["plan50"]>=rows[-1]["fixed_exact"]
    _,groups,details,questions = qa_section(load(folder/"qa.json"))
    assert len(details)==3*len(questions)==144
    assert sum(r["family"]=="all" for r in groups)==3
