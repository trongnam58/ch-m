"""Properties on development traces and logic primitives. No extra dataset."""
from dataclasses import replace
import pytest

from v5.graph import CASE, catalog
from v60.policy import Grant
from .bounds import Truth, NO, MAYBE, YES, POS, NEG, GAP, SKIP, Projection, guard
from .policy import classify, scope
from .run import read, score
from .service import summary


@pytest.fixture(scope="module")
def dev():
    return read(dev=True)


@pytest.mark.parametrize("value,negated",[(NO,YES),(YES,NO),(MAYBE,MAYBE)])
def test_bound_logic(value,negated):
    assert value.invert()==negated
    for b in Truth:
        assert min(value,b).invert()==max(value.invert(),b.invert())


def test_unknown_not_false():
    assert guard({},("x",">",0))==MAYBE
    assert guard({"x":False},("x",">",0))==MAYBE
    assert guard({"x":0},("x",">",0))==NO
    assert guard({"x":0.1},("x",">",0))==YES


def test_projection_invariance(dev):
    for q in dev:
        rows = q["events"]
        text = q["retrieved_chunk"]["text"]
        a,b = classify(rows,q["rule_id"],text)
        r,s = classify(list(reversed(rows)),q["rule_id"],text)
        assert (a.label,a.reason,b.label)==(r.label,r.reason,s.label)
        assert b.label==a.label or b.label==GAP
        assert all(0<=i<len(rows) for i in a.offsets)


def test_no_identifier_as_label(dev):
    for q in dev:
        g = Projection(q["events"])
        rule = catalog().get(q["rule_id"])
        if rule:
            assert g.evaluate(rule)==g.evaluate(replace(rule,key="anonymous"))
            assert g.evaluate(rule,True)==g.evaluate(replace(rule,key="anonymous"),True)
        assert scope("",g).label==SKIP
        assert scope("unrecognized subject",g).label==SKIP
        assert classify(q["events"],"unknown","")[0].label==SKIP


def test_unverified_join_and_temporal_order(dev):
    g = next(Projection(q["events"]) for q in dev if q["rule_id"]=="R04")
    i,j = sorted(range(len(g.rows)),key=lambda k:g.times[k])[:2]
    assert g.before(i,j)==YES and g.before(j,i)==NO and g.before(i,i)==NO
    assert g.linked(i,j)!=YES
    assert g.completed(i)==MAYBE
    old = g.times[j]
    g.times[j] = g.times[i]
    assert g.before(i,j)==g.before(j,i)==MAYBE
    g.times[j] = old


def test_filter_rejects_empty_and_mixed(dev):
    with pytest.raises(ValueError):
        Projection([])
    with pytest.raises(ValueError):
        Projection([dev[0]["events"][0],dev[1]["events"][0]])


def test_row_offsets_cannot_authorize_citations(dev):
    sample = next(q for q in dev if q["rule_id"]=="R20")
    rows = sample["events"]
    g = Grant(rows[0][CASE],"auditor","audit",True,False,False,
              frozenset(str(i) for i in range(len(rows))))
    for bad in (g,replace(g,revoked=True),replace(g,assigned=False),replace(g,acted=True)):
        assert summary(rows,bad,"R20")=={"kind":"withheld"}


def test_missing_output_is_a_miss():
    results = [{"gold":POS,"a":POS},{"gold":GAP,"a":SKIP},{"gold":NEG,"a":POS}]
    m,c = score(results,"a")
    assert (m["correct"],m["no_output"],m["false_compliance"])==(1,1,1)
    assert c[2]["recall"]==0
    assert m["decisive"]==2 and m["accuracy_decisive"]==50.0


def test_real_schema(dev):
    assert len(dev)==150
    assert all(not set(e)&{"OfferID","EventID","lifecycle:transition"}
               for q in dev for e in q["events"])
