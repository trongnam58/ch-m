"""An optional trusted attestation, never counted as a visible exact path.

A session is private server state. Never accept a session, grant, public key or
log revision from model output. Wire receipts contain only public predicates,
visible aliases, a random challenge, and a signature. No raw log commitment.
"""
from dataclasses import dataclass
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from v5.graph import CREATE, PENDING, encode
from v52.controls import YES
from v60.policy import Grant
from v61.policy import VALIDATE, Review
from v61.render import render as original
from .proof import obligations, positive

PREDICATES = {
    "R12": ("application_offer_order", "dispatch_if_recorded", "completed_call_before_each_validation"),
    "R15": ("verified_same_offer_dispatch", "within_14_days_before_each_cancel"),
    "R17": ("unique_accepted_offer_before_each_pending", "positive_score_on_linked_creation"),
    "R21": ("all_recorded_creations_checked", "positive_monthly_cost_for_remainder"),
}
ANCHORS = {"R12":VALIDATE, "R15":"A_Cancelled", "R17":PENDING, "R21":CREATE}
NOTES = {
    "R12":"Nguồn kiểm toán xác nhận thứ tự tạo, gửi nếu có và hoàn tất cuộc gọi trước mỗi lần xác nhận.",
    "R15":"Nguồn kiểm toán xác nhận đúng liên kết gửi offer trong 14 ngày trước mỗi lần hủy.",
    "R17":"Nguồn kiểm toán xác nhận liên kết chấp nhận duy nhất có điểm dương trước mỗi mốc chờ.",
    "R21":"Nguồn kiểm toán xác nhận đã kiểm tra đủ các lần tạo offer và điều kiện chi phí tháng dương.",
}


@dataclass(frozen=True)
class Session:
    grant: Grant
    subject: str
    revision: str
    code: str
    challenge: str
    expires: float


def open_session(review, grant, subject, code, *, authorized=False):
    """Call only after authenticating the subject and authorizing predicate disclosure."""
    if (authorized is not True or not isinstance(subject,str) or not subject.strip()
            or grant.level(review.graph.case)!="P2" or code not in PREDICATES):
        return None
    return Session(grant,subject,review.graph.revision,code,secrets.token_hex(24),
                   time.monotonic()+120)


def live(s, grant, subject, revision, code):
    return (isinstance(s,Session) and grant==s.grant and grant.level(grant.case)=="P2"
            and s.subject==subject and s.revision==revision and code==s.code
            and time.monotonic()<s.expires)


def body(s, view):
    refs = []
    for i,e in enumerate(view,1):
        if e.act != ANCHORS[s.code]:
            continue
        if e.life!="complete" or e.time is None or e.eid not in s.grant.events:
            return None
        if s.code=="R21" and not positive(e,"MonthlyCost"):
            return None
        refs.append({"ref":f"E{i}","activity":e.act})
    if not refs:
        return None
    return dict(version="v62-predicate-1",challenge=s.challenge,rule=s.code,
                predicates=list(PREDICATES[s.code]),anchors=refs)


def release(review, code, grant, subject, session, signing_key):
    packet = review.release(code,grant)
    if (packet.get("status")!=YES or packet["kind"]!="status"
            or not live(session,grant,subject,review.graph.revision,code)):
        return packet
    statement = body(session,review.allowed(grant))
    if not statement or not isinstance(signing_key,Ed25519PrivateKey):
        return packet
    groups = obligations(review).get(code)
    if not groups:
        return packet
    # Every terminal activation has to be visible for temporal controls. For R21,
    # the visible creations are checked locally and the issuer covers the rest.
    if code!="R21" and len(statement["anchors"])!=len(groups):
        return packet
    sig = signing_key.sign(encode(statement).encode()).hex()
    return dict(packet,attestation=statement | {"signature":sig})


def verify(packet, view, grant, subject, session, revision, pinned_key):
    """The caller resolves view, active session and issuer key independently."""
    if (not live(session,grant,subject,revision,packet.get("rule"))
            or packet.get("kind")!="status" or packet.get("status")!=YES
            or "evidence" in packet or packet.get("legal_verdict") is not None):
        return False
    receipt = packet.get("attestation")
    if not isinstance(receipt,dict):
        return False
    expected = body(session,view)
    if not expected or {k:v for k,v in receipt.items() if k!="signature"}!=expected:
        return False
    try:
        pinned_key.verify(bytes.fromhex(receipt["signature"]),encode(expected).encode())
    except (InvalidSignature,TypeError,ValueError,KeyError,AttributeError):
        return False
    return True


def explain(rows, code, grant, subject, signing_key, *, authorized=False):
    """Trusted adapter returns packet and private session separately."""
    from v5.graph import CASE
    if not rows or not grant.level(grant.case) or any(r.get(CASE)!=grant.case for r in rows):
        return {"kind":"withheld"},None
    review = Review(rows)
    s = open_session(review,grant,subject,code,authorized=authorized)
    return release(review,code,grant,subject,s,signing_key),s


def render(packet,view,grant,subject,session,revision,pinned_key):
    """Use a trusted v6.1 packet as input. Only the added receipt crosses a trust boundary."""
    text = original(packet)
    if not verify(packet,view,grant,subject,session,revision,pinned_key):
        return text
    refs = ", ".join(t["ref"] for t in packet["attestation"]["anchors"])
    return text + "\n" + NOTES[packet["rule"]] + "\nMốc được xem " + refs + (
        ". Xác nhận có chữ ký của nguồn tin cậy, chưa có đủ trích dẫn trực tiếp.")
