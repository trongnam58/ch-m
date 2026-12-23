"""Access decisions fail closed, and three ways to apply them agree."""

import random
from dataclasses import replace

import pytest

from v90.core.graph import ACT

from .. import kg, rights
from .conftest import RES, event, loan

TEAM = ("O_Created", "A_Concept", "A_Accepted", "O_Create Offer", "O_Sent (mail and online)")
DESK = ("A_Validating", "O_Returned", "A_Pending")


@pytest.fixture
def policy():
    return rights.approve(
        rights.Policy(
            roles={"VT1": frozenset(TEAM), "VT2": frozenset(DESK)},
            people={"User_2": "VT1", "User_3": "VT2", "User_4": "VT1"},
            vocabulary=frozenset(r[ACT] for r in loan()),
            auditors=frozenset({"User_9", "User_3"}),
        )
    )


def test_a_proposal_grants_nothing_until_approved(rows, policy):
    assert rights.decide(replace(policy, approved=""), "User_2", rights.HANDLE, rows) is None
    assert rights.decide(policy, "User_2", rights.HANDLE, rows).role == "VT1"


def test_an_edit_after_approval_cancels_it(rows, policy):
    wider = replace(policy, roles={**policy.roles, "VT1": policy.vocabulary})
    assert rights.decide(wider, "User_2", rights.HANDLE, rows) is None


@pytest.mark.parametrize("person", ["User_1", "User_77", "User_4", "", None, "nan"])
def test_unknown_uninvolved_and_system_users_are_refused(rows, policy, person):
    noisy = [*rows, event(12, "A_Pending", 13, None)]
    assert rights.decide(policy, person, rights.HANDLE, noisy) is None


def test_revoked_people_and_unknown_purposes_are_refused(rows, policy):
    gone = rights.approve(replace(policy, revoked=frozenset({"User_2"})))
    assert rights.decide(gone, "User_2", rights.HANDLE, rows) is None
    assert rights.decide(policy, "User_2", "curiosity", rows) is None


def test_a_case_without_events_is_refused_to_everyone(policy):
    for person, purpose in (("User_9", rights.AUDIT), ("User_2", rights.HANDLE)):
        assert rights.decide(policy, person, purpose, []) is None
        assert rights.decide(policy, person, purpose, iter(())) is None


def test_nobody_audits_a_case_they_worked_on(rows, policy):
    assert rights.decide(policy, "User_3", rights.AUDIT, rows) is None
    assert rights.decide(policy, "User_2", rights.AUDIT, rows) is None  # not an auditor
    full = rights.decide(policy, "User_9", rights.AUDIT, rows)
    assert rights.view(rows, full) == rows and not rights.hidden(full, policy.vocabulary)


def test_a_view_holds_the_role_types_and_own_events_only(rows, policy):
    access = rights.decide(policy, "User_3", rights.HANDLE, rows)
    seen = rights.view(rows, access)
    # O_Accepted is no VT2 type; User_3 performed this one.
    assert {r[ACT] for r in seen} == {*DESK, "O_Accepted"}
    assert "O_Accepted" in rights.hidden(access, policy.vocabulary)


def test_an_event_type_the_policy_never_saw_is_hidden(rows, policy):
    access = rights.decide(policy, "User_3", rights.HANDLE, rows)
    new = event(12, "X_Fraud Flag", 13, "User_2")
    assert new not in rights.view([*rows, new], access)
    assert "X_Fraud Flag" in rights.hidden(access, policy.vocabulary | {"X_Fraud Flag"})


def test_policy_files_round_trip_and_reject_unknown_content(policy):
    assert rights.load(rights.dump(policy)) == policy
    with pytest.raises(ValueError):
        rights.load({**rights.dump(policy), "bypass": True})
    with pytest.raises(ValueError):
        rights.load({**rights.dump(policy), "people": {"User_2": "VT9"}})


@pytest.mark.parametrize("field", ["revoked", "auditors", "vocabulary"])
def test_a_name_in_place_of_a_list_is_refused(policy, field):
    """Otherwise "User_2" would revoke the five people U, s, e, r and _."""
    with pytest.raises(ValueError):
        rights.load({**rights.dump(policy), field: "User_2"})


@pytest.mark.parametrize(
    "change",
    [{"roles": {"VT1": "A_Pending", "VT2": []}}, {"people": ["User_2"]}, {"people": {"User_2": ["VT1"]}}],
)
def test_roles_and_people_need_the_right_shape(policy, change):
    with pytest.raises(ValueError):
        rights.load({**rights.dump(policy), **change})


def test_proposed_roles_follow_what_people_did():
    logs = {}
    for i in range(12):
        logs[str(i)] = [{**r, RES: f"{r[RES]}{i % 4}" if r[RES] != "User_1" else "User_1"} for r in loan()]
    p = rights.propose(logs, roles=2)
    assert not p.approved and "User_1" not in p.people
    assert len({p.people[f"User_2{i}"] for i in range(4)}) == 1
    assert p.people["User_20"] != p.people["User_30"]
    assert "A_Pending" in p.roles[p.people["User_30"]]
    # Only the system user submits this type, so no role gets it by mining.
    assert all("A_Create Application" not in a for a in p.roles.values())


def test_graph_predicate_and_sql_return_the_same_events(policy):
    graph = kg.Knowledge(policy)
    rng = random.Random(1)
    for _ in range(30):
        rows = [{**r, RES: rng.choice(["User_1", "User_2", "User_3", None])} for r in loan()]
        for person in ("User_2", "User_3"):
            access = rights.decide(policy, person, rights.HANDLE, rows)
            if access is None:
                continue
            allowed = rights.view(rows, access)
            for rule in ("R05", "R06", "R12", "R16"):
                reads = [r for r in allowed if r[ACT] in kg.reads(rule)]
                early = graph.retrieve(rule, rows, access)
                late = graph.retrieve(rule, rows, access, early=False)
                assert [rows[i] for i in early.events] == reads
                assert late.events == early.events == kg.sql_retrieve(rule, rows, policy, access)
                assert early.forbidden == 0


def test_filtering_at_the_end_holds_forbidden_events(rows, policy):
    access = rights.decide(policy, "User_3", rights.HANDLE, rows)
    late = kg.Knowledge(policy).retrieve("R05", rows, access, early=False)
    assert late.forbidden > 0


def test_retrieval_reaches_the_law_and_who_may_see(rows, policy):
    graph = kg.Knowledge(policy)
    found = graph.retrieve("R05", rows, rights.decide(policy, "User_3", rights.HANDLE, rows))
    assert found.clause == "Art5(1)" and found.references
    assert graph.holders({"O_Created"}) == ["VT1"]
    assert graph.holders({"O_Created", "A_Pending"}) == []
