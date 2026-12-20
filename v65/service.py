"""Server adapter. Only the result of respond crosses the trust boundary."""
from v5.graph import CASE
from v60.policy import Grant
from v61.policy import Review
from v62.proof import obligations
from v63.caseqa import parse_intent, respond

from .completion import select_grant, certify
from .intent import decide


def ask(rows,base,subject,text,proposal=None,*,approval=None):
    """Pass a fresh trusted grant and (optional) current approval on every call."""
    denied = {"kind":"withheld"}
    if (not rows or not isinstance(base,Grant) or base.level(base.case)!="P2"
            or any(r.get(CASE)!=base.case for r in rows)):
        return denied
    intent = parse_intent(text,decide(text,proposal).raw()) if isinstance(text,str) else None
    if not intent:
        return denied
    review = Review(rows)
    proofs = obligations(review)
    try:
        selected = select_grant(review,base,subject,approval,proofs)
        packets,view = certify(review,selected,proofs)
    except ValueError:
        return denied
    return respond(intent,packets[intent.code],view,proofs)
