"""Rights on single fields. Two loans that differ only in what a person may not know look the same to them."""

import json
from dataclasses import replace

import pytest

from v10 import desk, fields, scope
from v10 import rules as engine
from v10.store import Answers
from v10.tests.test_actions import BOOK, MODEL, changed, loan
from v10.tests.test_flow import SEES_ALL, bench, studied  # noqa: F401 - shared fixtures
from v10.tests.test_objects_and_time import CHECK
from v90.base import rights, service
from v90.core.graph import ACT, CREATE, TIME
from v90.tests.conftest import flat_gate

SCORE, AMOUNT = "CreditScore", "OfferedAmount"
LIMIT = {
    "source": "Art2(2)",
    "point": "(c)",
    "quote": "total amount of credit less than EUR 200 or more than EUR 75 000",
}
EVERYONE = [("VT1", rights.HANDLE), ("VT2", rights.HANDLE), (rights.AUDITOR, rights.AUDIT)]


def table(*closed, only=None, vocabulary=fields.KNOWN):
    """Every right on every field, but for `closed`: (field, right)."""
    return fields.approve(
        fields.Grants(
            frozenset(
                (role, purpose, field, right)
                for role, purpose in EVERYONE
                for field in vocabulary
                for right in fields.RIGHTS
                if (field, right) not in closed and (only is None or role in only)
            )
        )
    )


def without(field, *kinds):
    return table(*((field, k) for k in kinds or fields.RIGHTS))


@pytest.fixture
def d(policy, known):
    seller = rights.approve(replace(policy, roles={**policy.roles, "VT1": policy.vocabulary}))
    exceptions = {CHECK.clause: [LIMIT]}
    return desk.Desk(seller, MODEL, known, flat_gate(0.3), BOOK, [CHECK], exceptions, (), table())


def told(d, tmp_path, rows, who=("User_2", rights.HANDLE), **more):
    """Everything this person gets, and the log an auditor of access reads."""
    folder = tmp_path / str(len(list(tmp_path.iterdir())))
    folder.mkdir()
    ledger = service.Ledger(folder / "a.jsonl")
    lines = desk.ask(d, {"c": rows}, ledger, Answers(folder / "b.json", BOOK, "x"), *who, "c", **more)
    log = [json.loads(x) for x in (folder / "a.jsonl").read_text(encoding="utf-8").splitlines()]
    kept = [{k: v for k, v in x.items() if k not in ("request", "time", "hash", "prev")} for x in log]
    return lines, kept


def test_an_unapproved_or_edited_table_grants_nothing():
    good = table()
    access = rights.Access("p", "VT1", rights.HANDLE, None)
    assert fields.held(good, access, "use") == fields.KNOWN
    assert fields.held(good._replace(approved=""), access, "use") == frozenset()
    assert (
        fields.held(good._replace(rows=good.rows | {("VT9", "handle", SCORE, "use")}), access, "use") == set()
    )
    assert fields.held(good, rights.Access("p", "VT1", rights.AUDIT, None), "use") == set()


def test_a_field_nobody_was_given_is_masked_and_so_is_one_nobody_knows():
    rows = [{**r, "Secret": "x"} for r in loan()]
    seen = fields.view(rows, rights.Access("p", "VT1", rights.HANDLE, None), without(SCORE))
    assert all(SCORE not in r and "Secret" not in r for r in seen)
    assert all(ACT in r and TIME in r for r in seen)


@pytest.mark.parametrize("bad", [
    {"rows": [["VT1", "handle", SCORE, "read"]], "approved": ""},
    {"rows": [["VT1", "sell", SCORE, "use"]], "approved": ""},
    {"rows": [["VT1", "handle", "Nothing", "use"]], "approved": ""},
    {"rows": "VT1", "approved": ""},
    {"approved": ""},
])  # fmt: skip
def test_a_table_with_an_unknown_word_is_refused(bad):
    with pytest.raises(ValueError):
        fields.load(bad)


# field -> two values that change what somebody with the right is told, and the check that reads it
PAIRS = {SCORE: ({SCORE: None}, {SCORE: 700}, "R17"), AMOUNT: ({AMOUNT: 90000}, {AMOUNT: 5000}, "R07")}


@pytest.mark.parametrize("kinds", [fields.RIGHTS, ("conclusion", "value"), ("use",)])
@pytest.mark.parametrize("field", PAIRS)
def test_two_loans_apart_in_a_masked_value_look_the_same(d, tmp_path, field, kinds):
    a, b, code = PAIRS[field]
    one, two = (changed(**{CREATE: x}) for x in (a, b))
    assert told(d, tmp_path, one)[0] != told(d, tmp_path, two)[0]  # who may know is told
    closed = d._replace(grants=without(field, *kinds))
    for rule in (code, None):
        assert told(closed, tmp_path, one, rule=rule) == told(closed, tmp_path, two, rule=rule)


def test_without_the_right_to_look_at_a_value_the_conclusion_stays_and_the_value_does_not(d, tmp_path):
    rows = changed(**{CREATE: {SCORE: 0}})
    full, closed = (
        told(d, tmp_path, rows)[0],
        told(d._replace(grants=without(SCORE, "value")), tmp_path, rows)[0],
    )
    assert full == closed


@pytest.mark.parametrize("field", [TIME, "EventID", "OfferID"])
def test_time_and_identifiers_are_needed_by_every_check(d, tmp_path, field):
    closed = d._replace(grants=without(field))
    lines = told(closed, tmp_path, loan())[0]
    assert len(lines) == 1 and "Chuyển" in lines[0]
    moved = changed(O_Accepted={TIME: "2016-01-01T10:00:00+00:00"}) if field == TIME else loan()
    assert told(closed, tmp_path, moved)[0] == lines


def test_the_request_goes_to_a_role_that_may_hear_the_answer(d, tmp_path):
    only_auditor = without(SCORE)
    rows = frozenset((rights.AUDITOR, rights.AUDIT, SCORE, k) for k in fields.RIGHTS)
    closed = d._replace(grants=fields.approve(only_auditor._replace(rows=only_auditor.rows | rows)))
    (line,) = told(closed, tmp_path, loan(), rule="R17")[0]
    assert rights.AUDITOR in line and SCORE not in line
    nobody = d._replace(grants=without(SCORE))
    assert fields.ADMIN in told(nobody, tmp_path, loan(), rule="R17")[0][0]


def test_role_purpose_and_a_right_taken_back(d, tmp_path):
    rows, taken = (loan(), rights.approve(replace(d.policy, revoked=frozenset({"User_2"}))))
    assert told(d, tmp_path, rows)[0] != [service.REFUSED]
    assert told(d, tmp_path, rows, who=("User_2", rights.AUDIT))[0] == [service.REFUSED]
    assert told(d._replace(policy=taken), tmp_path, rows)[0] == [service.REFUSED]
    other = d._replace(grants=table(only=("VT2",)))
    assert all("Chuyển" in x for x in told(other, tmp_path, rows)[0])


def test_no_table_at_all_is_how_v10_1_did_it(d, tmp_path):
    assert told(d._replace(grants=None), tmp_path, loan()) == told(d, tmp_path, loan())


def test_a_rule_on_a_field_reads_that_field(d):
    on_score = CHECK._replace(rule=CHECK.rule._replace(field=SCORE), control=None)
    assert SCORE in fields.needed(on_score.name, [on_score])
    assert fields.needed("R17", []) == fields.ALWAYS | {SCORE}
    assert isinstance(on_score.rule, engine.Rule)


def test_the_size_of_the_loan_stays_open_for_who_may_not_know_it():
    rows = fields.view(loan(), rights.Access("p", "VT1", rights.HANDLE, None), without(AMOUNT))
    assert scope.state(LIMIT["quote"], rows) == scope.OPEN


# through the screen


def test_the_command_line_is_closed_until_a_table_is_approved(studied):  # noqa: F811
    bench = studied  # noqa: F811
    from v10 import __main__ as cli

    cli.FIELDS.unlink()
    with pytest.raises(SystemExit, match="fields"):
        bench.next()
    bench.say("fields")
    made = json.loads(cli.FIELDS.read_text(encoding="utf-8"))
    assert made["approved"] == ""
    assert not any(r[3] == "value" for r in made["rows"])
    assert all("Chuyển" in x for x in bench.next())
    bench.say("fields", "approve")
    assert any("Chuyển" not in x for x in bench.next(who=SEES_ALL))
