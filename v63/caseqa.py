"""Local case answers. Never send an authorized packet, trace or case ID to an LLM."""
from dataclasses import dataclass
import re

from v5.graph import CASE
from v60 import RULES
from v61.policy import Review
from v61.verify import verified
from v62.proof import check_paths, obligations
from .engine import INTENTS


@dataclass(frozen=True)
class Intent:
    code: str
    kind: str


def parse_intent(text, prediction):
    found = re.findall(r"\bR\d{2}\b",text.upper())
    if (len(found)!=1 or found[0] not in RULES or not isinstance(prediction,dict)
            or set(prediction)!={"intent"} or prediction["intent"] not in INTENTS[:-1]):
        return None
    return Intent(found[0],prediction["intent"])


def respond(intent, packet, view, proofs):
    if (intent is None or packet.get("rule")!=intent.code or packet.get("kind")=="withheld"
            or intent.kind not in INTENTS[:-1]):
        return {"kind":"withheld"}
    if intent.kind=="status":
        return dict(rule=intent.code,kind="status",answer=packet["status"],refs=[])
    support = packet.get("support")
    if intent.kind=="exact":
        ok = packet["kind"]=="exact"
        if ok and not check_paths(packet,view,proofs.get(intent.code)):
            return {"kind":"withheld"}
        paths = packet.get("evidence",[]) if ok else []
    else:
        ok = bool(support and support["scope"]==intent.kind)
        if ok and not verified(packet,view):
            return {"kind":"withheld"}
        paths = [support["refs"]] if ok else []
    return dict(rule=intent.code,kind=intent.kind,answer=ok,refs=paths)


def ask_case(rows,grant,text,prediction):
    """Trusted server checks scope. Classifier may choose a question, never a grant."""
    intent = parse_intent(text,prediction)
    if (not intent or not rows or grant.level(grant.case)!="P2"
            or any(r.get(CASE)!=grant.case for r in rows)):
        return {"kind":"withheld"}
    review = Review(rows)
    return respond(intent,review.release(intent.code,grant),review.allowed(grant),obligations(review))
