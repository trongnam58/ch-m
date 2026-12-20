"""A small allowlisted expression language. Evaluation has no database/network access."""
from dataclasses import dataclass
from pathlib import Path
import re

from v5.graph import catalog, key, ROOT, sha
from v62.questions import documents, node, ranked, step
from v62.reader import answer as explicit_reader

HERE = Path(__file__).parent
OUT = ROOT/"results/loan/workflow_v63"
OLD = ROOT/"research/iciit2027/v62"
OPS = ("M","R","RM","RR","-")
JOIN = ("take","both","minus","reverse")
FORM = ("list","count","unknown")
INTENTS = ("status","exact","diagnostic","partial","unknown")
EMPTY = "EMPTY"
UNKNOWN = "UNKNOWN"


def digest(path):
    return sha(path.read_bytes().replace(b"\r\n",b"\n"))


def questions(filename="vi.txt"):
    entries = [s.split("|",1) for s in (HERE/filename).read_text(encoding="utf8").splitlines()]
    if len(dict(entries))!=len(entries) or len({s for _,s in entries})!=len(entries):
        raise ValueError("Duplicate utterance")
    return dict(entries)


def roots(text):
    # Entities in order of mention. No prediction, path, intent, or answer key.
    names = []
    for m in re.finditer(r"\b(R\d\d)\b|(?:khoản\s+(\d+)\s+)?điều\s+(\d+)\b",text,re.I):
        code,par,article = m.groups()
        if code:
            rule = catalog().get(code.upper())
            if rule is None:
                return ()
            names.append(node(rule.clause))
        else:
            names.append(article+("."+par if par else ""))
    return tuple(names) if 1<=len(names)<=2 and all(s in documents() for s in names) else ()


@dataclass(frozen=True)
class Plan:
    left: str
    right: str
    join: str
    form: str

    @classmethod
    def parse(cls, text, obj):
        if not isinstance(obj,dict) or set(obj)!={"left","right","join","form"}:
            return None
        p = cls(**obj)
        if (p.left not in OPS or p.right not in OPS or p.join not in JOIN
                or p.form not in FORM or p.form=="unknown"):
            return None
        n = len(roots(text))
        if (p.left=="-" or n==0 or (n==1)!=(p.join=="take")
                or (p.right=="-")!=(n==1) or (n==2 and p.left[-1]!=p.right[-1])):
            return None
        return p

    def paths(self):
        return (self.left,) if self.right=="-" else (self.left,self.right)


@dataclass(frozen=True)
class Evidence:
    answer: str = UNKNOWN
    sources: tuple = ()
    trace: tuple = ()


def fetch(text,plan,arm="graph",budget=4):
    """Shared text-only entity linker. Fallback ranks without predicted operations."""
    if arm not in ("graph","lookup") or not 1<=budget<=4:
        raise ValueError("Invalid retrieval mode")
    start = roots(text)
    ids = list(dict.fromkeys(start))
    if not ids:
        return ()
    docs = documents()
    if arm=="graph" and plan:
        for initial,ops in zip(start,plan.paths(),strict=True):
            for op in ops[:-1]:
                ids.extend(step(docs[initial],op))
    # Flat retrieval: BM25 over public IDs, explicit link fields and a lexical cue.
    terms = ["M"] if re.search("khái niệm|thuật ngữ",text,re.I) else ["R"]
    class Flat:
        roots = start
        choices = ()
        paths = (terms,)
    ids = [a for a in dict.fromkeys(ids+ranked(Flat)) if a in docs][:budget]
    return tuple(sorted(ids,key=lambda a:key("v63-shuffle",text,a)))


def read_rows(ids):
    return {a:{k:tuple(values) for k,values in documents()[a].items()} for a in ids}


def execute(start,plan,docs):
    """Pure. Read only the supplied rows. No best-effort answer for missing branches."""
    if not plan or not start or len(start)!=len(plan.paths()):
        return Evidence()
    sources,trace,values = set(),[],[]
    for root,ops in zip(start,plan.paths(),strict=True):
        frontier = {root}
        for op in ops:
            next_ids = set()
            for source in sorted(frontier):
                if source not in docs:
                    return Evidence()
                sources.add(source)
                values_here = tuple(sorted(docs[source].get(op,())))
                trace.append((source,op,values_here))
                next_ids.update(values_here)
            frontier = next_ids
        values.append(frontier)
    result = values[0]
    if plan.join=="both":
        result = result & values[1]
    elif plan.join=="minus":
        result = result - values[1]
    elif plan.join=="reverse":
        result = values[1] - result
    answer = str(len(result)) if plan.form=="count" else (",".join(sorted(result)) or EMPTY)
    return Evidence(answer,tuple(sorted(sources)),tuple(trace))


def symbolic(text,raw_plan,arm="graph"):
    plan = Plan.parse(text,raw_plan)
    if not plan:
        return Evidence()
    return execute(roots(text),plan,read_rows(fetch(text,plan,arm)))


def hybrid48(question,model):
    """The old suite supplies its own plan. The v6.2 executor has priority over a guess."""
    proof = explicit_reader(question)
    if proof["answer"]==UNKNOWN:
        return proof,"abstain"
    if model==proof:
        return proof,"confirmed"
    return proof,"repaired"


def resolve(text,raw_plan,model,arm="graph"):
    """Model provides a program and a candidate. Recompute every supported claim."""
    proof = symbolic(text,raw_plan,arm)
    if proof.answer==UNKNOWN:
        return proof,"abstain"
    if (model.answer,model.sources)==(proof.answer,proof.sources):
        return proof,"confirmed"
    return proof,"repaired"
