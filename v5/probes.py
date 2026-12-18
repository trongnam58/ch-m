"""Three abstention diagnostics. Never contribute to the 22 controls."""

from .graph import CREATE, DAY, SENT
from .symbolic import CONFLICT, NO, OFF, UNKNOWN, YES, summary


def response(g, a, act, days=None):
    if g.issue(a):
        return UNKNOWN
    status = NO
    for b in g.members(act):
        if b.life in {"start", "schedule", "resume", "suspend", "ate_abort"}:
            continue
        if act == "W_Call after offers" and b.owner and b.owner != a.owner:
            continue
        if b.time is not None and (
            b.time < a.time or days and b.time - a.time > days * DAY
        ):
            continue
        if g.issue(b) or b.time == a.time:
            status = UNKNOWN
        else:
            return YES
    return status


def contacts(g, channel):
    field = "case:RequestedAmount"
    for e in g.members(SENT, channel):
        amount = e.values.get(field)
        if type(amount) not in (int, float) or g.issue(e, True):
            yield UNKNOWN
        elif any(
            t.time is not None
            and t.time <= e.time
            and t.values.get(field) not in (None, amount)
            for t in g.events
        ):
            yield CONFLICT
        elif amount > 0:
            yield response(g, e, "W_Call after offers")


def terms(g):
    result = OFF
    for e in g.members(CREATE):
        value = e.values.get("NumberOfTerms")
        if type(value) not in (int, float) or g.issue(e):
            result = UNKNOWN
        elif value > 0:
            return YES
        elif result == OFF:
            result = NO
    return result


def diagnostics(g, channel):
    values = {
        "R25": (
            "rule",
            "UNSUPPORTED_BY_DIRECTIVE_TEXT",
            summary(
                response(g, e, "W_Call incomplete files", 30)
                for e in g.members("A_Validating")
            ),
        ),
        "R29": (
            "trace",
            "INAPPLICABLE_TRACE_NO_ACTIVATION",
            summary(contacts(g, channel)),
        ),
        "R30": ("trace", "MISSING_LOG_EVIDENCE_PHI_VIOLATION", terms(g)),
    }
    return {
        k: {
            "scope": scope,
            "type": kind,
            "clause": None,
            "technical_only": value,
            "decision": YES if k != "R25" and value == YES else UNKNOWN,
        }
        for k, (scope, kind, value) in values.items()
    }
