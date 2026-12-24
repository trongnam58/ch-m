"""Additional acceptance probes. Run explicitly with python -m pytest .../phan_vi_du.py.

The expected behaviour is a proposed contract for user review, not labels
for the experiment. Synthetic rows, temporary audit logs and no API calls.
"""

import sys
from collections import Counter
from dataclasses import replace

import pytest

from v10 import actions, desk, rules, scope
from v10.store import Answers
from v10.tests.test_actions import BOOK, MODEL, SENT, changed, loan
from v10.tests.test_objects_and_time import CHECK, RULE, accepted, made, sent
from v90 import repair
from v90.base import rights, service
from v90.core.graph import ACT, CASE, CREATE, LIFE, Graph
from v90.tests.conftest import flat_gate

QUOTE = "total amount of credit less than EUR 200 or more than EUR 75 000"


@pytest.fixture
def reviewer():
    access = rights.Access("sim", rights.AUDITOR, rights.AUDIT, None)
    policy = rights.approve(rights.Policy({}, {}, frozenset(r[ACT] for r in loan())))
    known = repair.mine([loan()] * 6)
    d = desk.Desk(policy, MODEL, known, flat_gate(0.3), BOOK, [CHECK], {})
    return d, access


def test_equal_time_does_not_depend_on_input_order():
    r = RULE._replace(every=False)
    before = [made("A"), made("B", 6), sent("A")]
    both = [accepted("A", EventID="ok"), accepted("B", EventID="bad")]
    x = rules.verdict(r, before + both)
    y = rules.verdict(r, before + both[::-1])
    assert x == y


def test_ask_authorization_and_revocation(reviewer, tmp_path):
    d, _ = reviewer
    policy = rights.approve(replace(d.policy, auditors=frozenset({"sim"})))
    revoked = rights.approve(replace(policy, revoked=frozenset({"sim"})))
    ledger = service.Ledger(tmp_path / "audit.jsonl")
    answers = Answers(tmp_path / "answers.json", BOOK, "demo")

    def ask(p, who, case, purpose=rights.AUDIT):
        return desk.ask(
            d._replace(policy=p),
            {"loan": loan()},
            ledger,
            answers,
            who,
            purpose,
            case,
            "R07",
        )

    assert (
        ask(policy, "outsider", "missing")
        == ask(policy, "outsider", "loan")
        == [service.REFUSED]
    )
    assert ask(policy, "sim", "loan", rights.HANDLE) == [service.REFUSED]
    assert ask(revoked, "sim", "loan") == [service.REFUSED]
    assert "Thứ tự đã đúng" in " ".join(ask(policy, "sim", "loan"))
    assert sum(row["event"] == service.DENIED for row in ledger.lines()) == 4


@pytest.mark.parametrize(
    ("amount", "want"), [(5000, scope.CLEAR), (90000, scope.APPLIES)]
)
def test_valid_offer(amount, want):
    assert scope.state(QUOTE, [made("A", OfferedAmount=amount), accepted("A")]) == want


@pytest.mark.parametrize(
    "rows",
    [
        [made("A"), made("A", 6), accepted("A"), accepted("B", EventID="x")],
        [made("A", **{LIFE: "start"}), accepted("A")],
        [made("A"), accepted("A", 4)],
        [made("A", OfferedAmount=float("inf")), accepted("A")],
    ],
    ids=[
        "missing_B_duplicate_A",
        "incomplete_creation",
        "accepted_before_creation",
        "infinite_amount",
    ],
)
def test_exception_evidence_is_ambiguous(rows):
    assert scope.state(QUOTE, rows) == scope.OPEN


@pytest.mark.parametrize(
    "score", [float("inf"), "inf", True], ids=["infinity", "infinity_string", "boolean"]
)
def test_malformed_credit_score_is_not_good_evidence(score):
    r = RULE._replace(field="CreditScore", needed=((CREATE,),))
    assert rules.verdict(r, [made("A", CreditScore=score), accepted("A")]) == rules.UNK


def test_keep_both_document_requirements(reviewer):
    d, access = reviewer
    checks = [
        CHECK._replace(
            control=None, claims=(claim,), rule=RULE._replace(id=code), always=True
        )
        for claim, code in [("Alpha", "rA"), ("Beta", "rB")]
    ]
    messages = []
    for order in [checks, checks[::-1]]:
        steps = desk.work(
            d._replace(checks=order), loan(), access, [c.rule.id for c in order], {}, ()
        )
        messages.append(" ".join(desk.say(step) for step in steps))
    print(messages)
    assert all("Alpha" in t and "Beta" in t for t in messages)


def test_cross_case_input_at_desk_boundary(reviewer):
    d, access = reviewer
    rows = changed(**{SENT: {CASE: "different"}})
    with pytest.raises(ValueError, match="Mixed applications"):
        Graph.build(rows, "fixture")
    try:
        steps = desk.work(d, rows, access, ["R07"], {}, ())
    except ValueError:
        return
    print(steps)
    assert not any(s.kind == actions.PROOF and "Thứ tự đã đúng" in s.why for s in steps)


def test_trace_one_r07_request(reviewer):
    """Observation only. The implementation is free to change how it evaluates rules."""
    d, access = reviewer
    counts = Counter()
    names = {
        "build",
        "retrieve",
        "mend",
        "sql",
        "profile",
        "integrity",
        "look",
        "judge",
        "verdict",
        "level",
    }

    def collect(frame, action, trace):
        mod = str(frame.f_globals.get("__name__", ""))
        name = frame.f_code.co_name
        if (
            action == "call"
            and mod.startswith(("v90.", "v10.", "openlaw."))
            and name in names
        ):
            counts[mod + "." + name] += 1

    old = sys.getprofile()
    try:
        sys.setprofile(collect)
        steps = desk.work(d, loan(), access, ["R07"], {}, ())
    finally:
        sys.setprofile(old)
    print(counts)
    assert steps
