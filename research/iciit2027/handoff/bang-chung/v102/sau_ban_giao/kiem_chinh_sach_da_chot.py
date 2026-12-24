import shutil,tempfile
from collections import Counter
from pathlib import Path
from v10 import __main__ as m, cases, desk, session, choose
from v10.store import Answers
from openlaw import questions
from v90 import facts
from v90.base import rights
import dataclasses
w,g=facts.dev(),cases.release(); b=w.base; ns=sorted(b.clean)
pol=rights.approve(dataclasses.replace(b.policy,auditors=b.policy.auditors|{"kiểm"}))
d=desk.Desk(pol,b.models[ns[0]][0],w.known[ns[0]][0],g,questions.load(),[],{})
q=m._answers()
for ans in(False,True):
  with tempfile.TemporaryDirectory() as h:
    p=Path(h)/'answers.json'
    if ans: shutil.copyfile(q.path,p)
    a=Answers(p,q.book,q.law)
    s=session.Setting(lambda:d,a,"kiểm",rights.AUDIT,session.nobody,0,choose.costs({}),lambda o,c: choose.ranked(choose.requests(o,c)),list(b.gold[ns[0]]),None)
    r=session.run(s,b.clean,ns); v=session.verdicts(s,r)
  c=Counter((k[1],x) for k,x in v.items() if b.gold[k[0]][k[1]] in('SATISFIED','VIOLATION'))
  print(ans,Counter(x for (_,x),n in c.items() for _ in range(n)),{k:n for (k,x),n in c.items() if x=='VIOLATION'},{x:n for (k,x),n in c.items() if k=='R12'})
  if ans:
    case=next(n for n in ns if b.gold[n]['R12']=='VIOLATION')
    acc=rights.decide(pol,"kiểm",rights.AUDIT,b.clean[case]); view=desk._look(d,b.clean[case],acc)
    print([desk.say(x) for x in desk._work(d,view,['R12'],a.current() or q.current(),[],{},{})])
    from v10 import explain; print(explain.trace(d,b.clean[case],acc,['R12'],q.current(),[],{}))
