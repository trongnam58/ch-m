"""Independent offline checks. Count explicit abstentions separately from invalid syntax."""
from collections import Counter
from dataclasses import asdict
import json
from random import Random

from v60.data import require
from v62.questions import bank
from v63.audit import Gold, labels, replay
from v63.engine import (Plan, Evidence, UNKNOWN, digest, execute, fetch, questions, read_rows,
                        roots, symbolic)
from .bpic import ARMS, gold_cases, validate
from .live import HERE, OLD, check, texts
from .parser import compose, normalize, DECLINE


def load(path):
    return json.loads(path.read_bytes())


def audit():
    cfg = load(HERE/"protocol.json")
    require(cfg["parser_sha256"]==digest(HERE/"parser.py"),"Parser changed")
    data = texts("policy")
    forbidden = {tuple(sorted(it.query.roots)) for it in bank()}
    known = questions() | questions("blind.txt")
    forbidden.update(tuple(sorted(roots(s))) for s in known.values())
    require(not set(data.values())&set(known.values()),"Reused utterance")
    raw = [s.split() for s in (HERE/"gold.txt").read_text(encoding="utf8").splitlines()]
    programs = {i:Plan(*v) for i,*v in raw}
    e = cfg["evaluation"]
    groups = [f"Q{k:02}" for k in range(1,e["policy_pairs"]+1)]
    require(set(programs)==set(data)=={q+s for q in groups for s in "ab"}
            and len(raw)==len(data),"Wrong coverage")
    result = {}
    for pair in groups:
        a,b = pair+"a",pair+"b"
        subjects = roots(data[a])
        signature = tuple(sorted(subjects))
        require(subjects and subjects==roots(data[b]) and signature not in forbidden,
                "Repeated or mismatched subject "+pair)
        forbidden.add(signature)
        require((programs[a]==DECLINE)==(programs[b]==DECLINE),"Mixed pair")
        for i in (a,b):
            plan = programs[i]
            require(plan==DECLINE or Plan.parse(data[i],asdict(plan))==plan,"Bad type "+i)
            result[i] = Gold(plan,replay(data[i],plan))
    require(sum(x.plan==DECLINE for x in result.values())==2*e["unsupported_pairs"],"Bad split")
    return result


def encode(p):
    return " ".join((p.left,p.right,p.join,p.form)) if p else "invalid"


def run_one(i,t,g,proposal,arm,split):
    analysis = None if arm=="v63" else compose(t,proposal if arm=="v64" else None)
    s = t if analysis is None else normalize(t)
    raw = proposal if analysis is None else analysis.raw()
    plan = DECLINE if raw==asdict(DECLINE) else Plan.parse(s,raw)
    evidence = symbolic(s,raw)
    flat = symbolic(s,raw,"lookup")
    out = g.plan.form=="unknown"
    exact = (plan==DECLINE) if out else plan==g.plan
    target = g.evidence
    def correct(proof):
        if out:
            return exact and proof==Evidence()
        return proof.answer==target.answer and proof.sources==target.sources
    if evidence.answer!=UNKNOWN:
        rows = read_rows(fetch(s,plan))
        require(execute(roots(s),plan,dict(reversed(list(rows.items()))))==evidence,
                "Unstable evidence")
        for source in evidence.sources:
            subset = {a:d for a,d in rows.items() if a!=source}
            require(execute(roots(s),plan,subset)==Evidence(),"Missing evidence accepted")
    return dict(split=split,id=i,arm=arm,text=t,subjects="|".join(roots(t)),supported=int(not out),
                gold=encode(g.plan),prediction=encode(plan),exact=int(exact),
                hops=int(not out and plan is not None and plan.paths()==g.plan.paths()),
                join=int(not out and plan is not None and plan.join==g.plan.join),
                form=int(not out and plan is not None and plan.form==g.plan.form),
                gold_answer=target.answer,gold_sources="|".join(target.sources),
                over_budget=int(len(target.sources)>4),answer=evidence.answer,
                sources="|".join(evidence.sources),unknown=int(evidence.answer==UNKNOWN),
                joint=int(correct(evidence)),faithful=int(exact and correct(evidence)),
                lookup=int(correct(flat)),invalid=int(plan is None),
                cues="|".join(analysis.cues) if analysis else "",
                hints="|".join(analysis.model_fields) if analysis else "")


def policy(raw):
    gold = audit()
    proposed = check("policy",raw)
    old = load(OLD/"plans.json")["plans"]
    rows = []
    for split,data,target,hints in (("new",texts("policy"),gold,proposed),
            ("dev48",questions(),labels(),old),
            ("dev24",questions("blind.txt"),labels("blind_gold.txt"),old)):
        for i,t in data.items():
            for arm in ARMS:
                rows.append(run_one(i,t,target[i],hints[i],arm,split))
    return rows


def summarize(rows):
    metrics = []
    for split in ("new","dev48","dev24"):
        for arm in ARMS:
            part = [r for r in rows if r["split"]==split and r["arm"]==arm]
            pos = [r for r in part if r["supported"]]
            neg = [r for r in part if not r["supported"]]
            m = dict(split=split,arm=arm,n=len(part),supported=len(pos),unsupported=len(neg),
                     refused=sum(r["joint"] for r in neg),combined=sum(r["joint"] for r in part),
                     plan_all=sum(r["exact"] for r in part),invalid=sum(r["invalid"] for r in part),
                     hint_used=sum(bool(r["hints"]) for r in part))
            for name in ("exact","joint","faithful","lookup","form","hops","over_budget","unknown"):
                m[name] = sum(r[name] for r in pos)
            multi = [r for r in pos if "|" in r["subjects"]]
            m.update(binary=len(multi),join=sum(r["join"] for r in multi))
            metrics.append(m)
    return metrics


def paired(rows):
    settings = load(HERE/"protocol.json")["evaluation"]
    d = {(r["id"],r["arm"]):r for r in rows if r["split"]=="new"}
    results = {}
    for name,field,subset in (("exact","exact",1),("joint","joint",1),("refusal","joint",0),
                              ("combined","joint",None)):
        ids = sorted(i for (i,a),r in d.items() if a=="v63" and
                     (subset is None or r["supported"]==subset))
        groups = sorted({i[:-1] for i in ids})
        score = {arm:[sum(d[g+s,arm][field] for s in "ab") for g in groups] for arm in ARMS}
        delta = [b-a for a,b in zip(score["v63"],score["v64"],strict=True)]
        rng = Random(settings["seed"])
        sims = sorted(100*sum(rng.choices(delta,k=len(groups)))/len(ids)
                      for _ in range(settings["draws"]))
        change = {i:d[i,"v64"][field]-d[i,"v63"][field] for i in ids}
        results[name] = dict(n=len(ids),pairs=len(groups),delta_pp=round(100*sum(delta)/len(ids),2),
                             ci95_pp=[round(sims[int((len(sims)-1)*q)],2) for q in (.025,.975)],
                             both_correct={a:v.count(2) for a,v in score.items()},
                             fixed=[i for i,v in change.items() if v>0],
                             lost=[i for i,v in change.items() if v<0])
    return results


def cases(data,raw,split):
    validate(data,load(OLD/(split+".json")),raw)
    for f,h in data["code"].items():
        require(digest(HERE/f)==h,"Code drift "+f)
    metrics = data["metrics"]
    n = data["cohort"]["cases"]
    rows = []
    for i,(code,kind) in gold_cases().items():
        for arm in ARMS:
            ident = arm+"-"+i
            pred = data["intents"][arm][i]
            rows.append(dict(split=split,id=i,arm=arm,text=texts("case")[i],rule=code,
                             gold=kind,prediction=pred,exact=int(pred==kind),n=n,
                             **{k:metrics[ident+"/"+k] for k in
                                ("match","has_refs","matched_refs","withheld")}))
    return rows
