from dataclasses import replace
from itertools import combinations
import json
from random import Random
import unicodedata

import pytest

from v5.graph import CASE
from v60 import RULES
from v61.policy import Review
from v62.proof import covers, obligations
from v62.allocation import channel
from v62.test_v62 import grant, sample, costs, accepted
from .completion import Approval, optimize, select_grant, certify
from .intent import decide
from .live import bank, batches
from .routing import labels
from .service import ask


@pytest.mark.parametrize("text,kind",[
    ("Với R21, một phần trong toàn bộ bằng chứng thôi sao?", "partial"),
    ("Tôi hỏi mốc đối soát R17 chứ không phải kết quả.", "diagnostic"),
    ("R12 có thấy chứng cứ từ đầu đến cuối không?", "exact"),
    ("R20 có thiếu mắt xích nào để tự kiểm chứng?", "exact"),
    ("R21 chỉ có vài bước của cả bộ chứng minh à?", "partial"),
    ("Thay vì hỏi trạng thái, tôi cần mốc để rà lại R12.", "diagnostic"),
    ("Đừng cho xem chứng cứ, chỉ cần nhãn R15.", "status"),
    ("R21 cần trạng thái và xem một đoạn dẫn chứng", "unknown"),
    ("R21 có cả bộ hay chỉ một đoạn?", "unknown"),
    ("R21 trạng thái, khỏi kèm số tài khoản", "unknown"),
    ("R12 và R21 cùng đạt?", "unknown"),("R19 trạng thái gì?", "unknown"),
    ("R21 "+"a"*650,"unknown"),("","unknown")])
def test_scope(text,kind):
    assert decide(text,{"intent":"status"}).kind==kind
    assert decide(unicodedata.normalize("NFD",text),{"intent":"status"}).kind==kind


def test_reference_without_case_data():
    seen = []
    for ids,msg,fmt,_ in batches():
        data = json.loads(msg[-1]["content"])
        assert data=={k:bank()[q] for k,q in ids.items()}
        assert all(q not in msg[-1]["content"] for q in ids.values())
        assert fmt["json_schema"]["strict"]
        seen.extend(ids.values())
    assert sorted(seen)==sorted(bank()) and len(labels())==92


def test_joint_choice_reuses_authorized_events_and_covers_all_triggers():
    proofs = {"R12":((("x",),("s",)),(("y",),)),
              "R17":((("s","y"),),),"R21":((("z",),),)}
    pool = frozenset("sxzy")
    assert optimize(proofs,frozenset(),pool,2)=={"s","y"}
    assert optimize(proofs,frozenset(),pool,1)=={"z"}
    assert optimize(proofs,frozenset(),pool-{"z"},1)==set()
    assert optimize(proofs,pool,pool,3)==set()


def test_selection_is_optimal_against_exhaustive_small_instances():
    rng = Random(6505)
    events = list("abcdefgh")
    for _ in range(150):
        visible = frozenset(rng.sample(events,2))
        pool = visible|frozenset(rng.sample(events,5))
        proofs = {c:tuple(tuple(tuple(rng.sample(events,rng.randint(1,3)))
                                 for _ in range(rng.randint(1,3)))
                          for _ in range(rng.randint(1,3))) for c in RULES}
        limit = rng.randrange(4)
        def cost(s):
            return -sum(covers(p,visible|set(s)) for p in proofs.values()),len(s),sorted(s)
        exhaustive = min((item for i in range(limit+1)
                          for item in combinations(sorted(pool-visible),i)),key=cost)
        assert optimize(proofs,visible,pool,limit)==set(exhaustive)


@pytest.mark.parametrize("make,indices,code",[(costs,[1],"R21"),(accepted,[5],"R17"),
                                               (sample,[6],"R15"),(sample,[0,5],"R12")])
def test_complete_paths_only_and_default_no_approval(make,indices,code):
    rows = make()
    r = Review(rows)
    g = grant([rows[i] for i in indices])
    text = f"Tôi có đủ bằng chứng trực tiếp cho {code} chưa?"
    fixed = ask(rows,g,"viewer",text)
    assert fixed["answer"] is False and not fixed["refs"]
    pool = g.events | frozenset(e.eid for e in r.graph.events if channel(e))
    approval = Approval("viewer",r.graph.revision,g,pool,3)
    assert ask(rows,g,"viewer",text,approval=replace(
        approval,pool=grant(rows).events))=={"kind":"withheld"}
    out = ask(rows,g,"viewer",text,approval=approval)
    assert out["answer"] and out["refs"]
    assert ask(rows,g,"viewer",text,approval=replace(approval,budget=0))==fixed
    assert ask(rows,g,"viewer",text,approval=replace(approval,pool=g.events))==fixed
    assert ask(rows,g,"viewer",text)==fixed
    assert all(s not in json.dumps(out) for s in ("private1","MonthlyCost","CreditScore","44002"))


def test_approval_is_bound_to_current_server_state():
    rows = costs()
    r = Review(rows)
    g = grant(rows[:2])
    a = Approval("A",r.graph.revision,g,grant(rows).events,1)
    text = "R21 có đủ chứng cứ?"
    assert ask(rows,g,"A",text,approval=a)["answer"]
    for bad in (replace(a,subject="B"),replace(a,revision="wrong"),
                replace(a,base=grant([])),replace(a,pool=a.pool|{"other"}),
                replace(a,pool=frozenset()),replace(a,budget=True),replace(a,budget=4),
                replace(a,budget=-1),replace(a,pool=set(a.pool)),{"approved":True}):
        assert ask(rows,g,"A",text,approval=bad)=={"kind":"withheld"}
    for bad in (replace(g,revoked=True),replace(g,acted=True),replace(g,assigned=False),
                replace(g,role="operator",purpose="status"),replace(g,case="other")):
        assert ask(rows,bad,"A",text,approval=a)=={"kind":"withheld"}
    assert ask(rows,g,"B",text,approval=a)=={"kind":"withheld"}
    assert ask(rows+[rows[0]|{CASE:"other"}],g,"A",text)=={"kind":"withheld"}
    assert ask(rows,g,"A","R21 có đủ căn cứ?",{"pool":a.pool})["answer"] is False
    with pytest.raises(ValueError):
        select_grant(r,g,"",a,obligations(r))
    with pytest.raises(ValueError):
        certify(r,grant(rows),{})


def test_never_promote_unverified_or_negative():
    rows = costs()
    rows[-1]["MonthlyCost"] = 0
    r = Review(rows)
    g = grant(rows[:2])
    a = Approval("A",r.graph.revision,g,grant(rows).events,2)
    answer = ask(rows,g,"A","R21 đã đủ bằng chứng chưa?",approval=a)
    assert answer["answer"] is False and not answer["refs"]


def test_import_is_pinned_and_non_overwriting(tmp_path,monkeypatch):
    from hashlib import sha256
    from . import benchmark
    src = tmp_path/"source"
    dest = tmp_path/"local"
    src.mkdir()
    monkeypatch.setattr(benchmark,"PINS",{"a.json":sha256(b"[]\n").hexdigest(),
                                          "b.parquet":sha256(b"demo").hexdigest()})
    (src/"a.json").write_bytes(b"[]\r\n")
    (src/"b.parquet").write_bytes(b"wrong")
    with pytest.raises(ValueError):
        benchmark.copy_inputs(src,dest)
    assert not dest.exists()
    (src/"b.parquet").write_bytes(b"demo")
    benchmark.copy_inputs(src,dest)
    benchmark.copy_inputs(src,dest)
    assert (dest/"a.json").read_bytes()==b"[]\r\n"
    (dest/"a.json").write_bytes(b"local work")
    with pytest.raises(ValueError):
        benchmark.copy_inputs(src,dest)
    assert (dest/"a.json").read_bytes()==b"local work"
