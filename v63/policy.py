"""Server interface for reviewed, public policy questions, with an optional raw reader."""
from dataclasses import asdict

from v62.questions import TERMS
from v61.language import request
from .confirm import packet
from .engine import Evidence, Plan, UNKNOWN, fetch, roots, resolve, symbolic
from .live import sanitize
from .planner import parse_public


def decode_reader(text,plan,arm,response):
    """Map only local citation slots returned by this reader to policy node IDs."""
    obj = sanitize(arm,response)
    if not obj:
        return Evidence("INVALID")
    ids = fetch(text,Plan.parse(text,plan),arm)
    if any(int(i)>len(ids) for i in obj["cite"]):
        return Evidence("INVALID")
    refs = tuple(sorted(ids[int(i)-1] for i in obj["cite"]))
    return Evidence(obj["answer"],refs)


def present(proof):
    if proof.answer in (UNKNOWN,"INVALID"):
        return "Chưa đủ căn cứ trong danh mục để trả lời."
    legend = {v:k for k,v in TERMS.items()}
    value = ", ".join(legend.get(x,x) for x in proof.answer.split(","))
    if value=="EMPTY":
        value = "Tập kết quả rỗng"
    return value+". Dòng nguồn "+", ".join(proof.sources)+"."


def ask_public(client,token,text,*,compare_reader=False):
    """Only for public policy text. Sensitive case questions use caseqa.ask_case locally."""
    if not isinstance(text,str) or len(text)>600 or not roots(text):
        return asdict(Evidence())
    plan = parse_public(client,token,text)
    if not compare_reader or not Plan.parse(text,plan):
        return asdict(symbolic(text,plan))
    messages,fmt = packet({"u0":("single",text)},{"single":plan},"graph")
    obj,_ = request(client,token,messages,fmt)
    response = obj.get("u0") if isinstance(obj,dict) else None
    proposed = decode_reader(text,plan,"graph",response)
    proof,action = resolve(text,plan,proposed)
    return dict(**asdict(proof),action=action)
