import json
from dataclasses import asdict, replace
import unicodedata

import pytest
from v62.test_v62 import grant, costs
from v63.engine import Evidence, Plan, symbolic
from .bpic import gold_cases
from .live import texts, prompts, check, DEST
from .parser import compose, answer, DECLINE, local_case
from .scores import audit, run_one, load


@pytest.mark.parametrize("text,want",[
    ("KHOẢN 2 Điều 11 nhắc mấy từ khóa?",Plan("M","-","take","count")),
    ("Đi hai chặng từ R12 thì gặp các đích nào?",Plan("RR","-","take","list")),
    ("Thuật ngữ nào ở nơi được R12 dẫn tới cũng có ở chính R21?",Plan("RM","M","both","list")),
    ("R15 và R12 nhắc những thuật ngữ chung nào?",Plan("M","M","both","list")),
    ("Các khái niệm có ở R21 nhưng không có tại R17?",Plan("M","M","minus","list")),
    ("So với R21 thì R17 có thêm mấy khái niệm?",Plan("M","M","reverse","count")),
    ("Điều 3 có hiệu lực ngày nào?",DECLINE),
    ("R17 R20 R12 có chung thuật ngữ nào?",DECLINE),
    ("Điều 999 có bao nhiêu thuật ngữ?",DECLINE),
    ("",DECLINE),(None,DECLINE),("R12 thuật ngữ"+" "*650,DECLINE)])
def test_composition(text,want):
    assert compose(text).plan==want
    if isinstance(text,str):
        assert compose(unicodedata.normalize("NFD",text)).plan==want


def test_typed_hints_only():
    t = "Đếm khái niệm của R17 và R21"
    assert compose(t).plan==DECLINE
    valid = dict(left="M",right="M",join="both",form="list")
    p = compose(t,valid)
    assert p.model_fields==("join",) and p.plan==Plan("M","M","both","count")
    for bad in ({"extra":"sql"},{"join":"take"},{"left":"R"},{"form":"unknown"}):
        assert answer(t,valid|bad)==Evidence()


@pytest.mark.parametrize("topic",["case","policy"])
def test_public_input_only(topic):
    seen = []
    for ids,batch,msg,fmt in prompts(topic):
        data = json.loads(msg[1]["content"])
        assert fmt["json_schema"]["strict"]
        assert set(data)==set(ids)
        for k,i in ids.items():
            assert k.startswith("u") and i not in msg[1]["content"]
            v = data[k]
            if topic=="policy":
                assert set(v)=={"cau","vi_tri"}
                v = v["cau"]
            assert v==batch[k]==texts(topic)[i]
            seen.append(i)
    assert sorted(seen)==sorted(texts(topic))


def test_gold_has_independent_edge_replay_and_fixed_budget():
    data = texts("policy")
    for i,g in audit().items():
        proof = symbolic(data[i],asdict(g.plan))
        if len(g.evidence.sources)>4 or g.plan==DECLINE:
            assert proof==Evidence()
        else:
            assert (proof.answer,proof.sources)==(g.evidence.answer,g.evidence.sources)
    assert len(gold_cases())==32


def test_invalid_is_not_explicit_refusal():
    t = texts("policy")["Q19a"]
    g = audit()["Q19a"]
    assert not run_one("Q19a",t,g,{},"v63","new")["joint"]
    assert run_one("Q19a",t,g,asdict(DECLINE),"v63","new")["joint"]


def test_revoked_grant_not_overridden_by_hint():
    rows = costs()
    g = grant(rows[:-1])
    t = "R21 cho xem một phần bằng chứng à?"
    assert local_case(rows,g,t,{"intent":"exact"})["answer"]
    for bad in (replace(g,revoked=True),replace(g,acted=True),replace(g,case="other")):
        assert local_case(rows,bad,t,{"intent":"exact"})=={"kind":"withheld"}
    assert local_case(rows,g,"Tên thật của R21?",{"intent":"status"})=={"kind":"withheld"}


def test_frozen_proposals_checked():
    if not (DEST/"policy.json").exists():
        pytest.skip("No published snapshot")
    raw = load(DEST/"policy.json")
    assert len(check("policy",raw))==120
    raw["calls"][0]["pin"]="changed"
    with pytest.raises(ValueError):
        check("policy",raw)
