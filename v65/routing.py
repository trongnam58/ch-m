"""Frozen requests and paired predictions. Only expected() reads labels to score packets."""
from collections import Counter
import json

from v60 import RULES
from v60.data import require
from v63.audit import case_labels
from v63.caseqa import Intent, parse_intent
from v63.engine import questions, INTENTS
from v64.bpic import gold_cases
from v64.live import check as old_check, texts
from v64.parser import case_prediction
from . import HERE, BASE
from .intent import decide
from .live import bank, check

ARMS = ("v64","local","v65")


def read(path):
    return json.loads(path.read_bytes())


def inputs():
    return questions("case_vi.txt") | texts("case") | bank()


def labels():
    rows = [s.split() for s in (HERE/"labels.txt").read_text(encoding="utf8").splitlines()]
    gold = {i:(code,kind) for i,code,kind in rows}
    require(len(rows)==len(gold)==48 and set(gold)==set(bank()),"Wrong D set")
    require(len(set(inputs().values()))==92,"Template reuse")
    counts = Counter(gold.values())
    require(all(counts[code,kind]==2 for code in RULES for kind in INTENTS[:-1])
            and sum(kind=="unknown" for code,kind in gold.values())==8,"Intent balance")
    for i,t in bank().items():
        require(parse_intent(t,{"intent":"status"})==Intent(gold[i][0],"status"),"Rule code")
    return case_labels() | gold_cases() | gold


def build(saved):
    texts_all = inputs()
    old = read(BASE.parent/"v63/external.json")["predictions"]
    hints = old | old_check("case",read(BASE/"case.json")) | check(saved)
    requests,summary = [],{}
    for arm in ARMS:
        for i,text in texts_all.items():
            hint = hints[i]
            if arm=="v64":
                obj = case_prediction(text,hint)
                cue = "v64"
            else:
                decision = decide(text,hint if arm=="v65" else None)
                obj,cue = decision.raw(),decision.cue
            pred = parse_intent(text,obj)
            tag = arm+"-"+i
            summary[tag] = {"intent":pred.kind if pred else "unknown","cue":cue}
            requests.append((tag,pred,i))
    gold = labels()
    return [(tag,pred,gold[q]) for tag,pred,q in requests],summary


def expected(review,packets,code,kind):
    if kind=="unknown":
        return {"kind":"withheld"}
    packet = packets[code]
    refs = []
    if kind=="status":
        answer = review.record["decisions"][code]
    elif kind=="exact":
        answer = packet["kind"]=="exact"
        refs = packet.get("evidence",[])
    else:
        answer = packet.get("support",{}).get("scope")==kind
        if answer:
            refs = [packet["support"]["refs"]]
    return dict(rule=code,kind=kind,answer=answer,refs=refs)
