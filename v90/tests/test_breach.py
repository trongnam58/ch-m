"""The breach answer: only for approved pairs, fixed once, dated by what the person sees."""

import json
from dataclasses import replace

import pytest

from v90.base import rights
from v90.base import service as service89
from v90.core.graph import ACT, DAY
from v90.logic import invariants
from v90.logic.assumptions import NO, OFF, UNK, YES

from .. import breach, service
from .conftest import dependencies, flat_gate, loan

MODEL = invariants.mine([invariants.profile(loan())] * 6)
ASK = "Vì sao R{:02}?"
LATER = breach.WAIT * DAY


@pytest.fixture
def desk(policy, known):
    return service.Desk(policy, MODEL, flat_gate(0.3), known)


def closed(desk):
    """Concludes nothing for a role view, everything for the checker's whole log."""
    cuts = {k: (2.0 if k.startswith("limited") else 0.3) for k in next(iter(desk.release.all_cuts.values()))}
    release = replace(desk.release, all_cuts=dict.fromkeys(desk.release.all_cuts, cuts))
    return service.Desk(desk.policy, MODEL, release, dependencies())


def granted(policy, *codes, quiet=False):
    form = replace(breach.propose(policy), quiet=quiet)
    return breach.approve(replace(form, rules={r: frozenset(codes) for r in form.rules}))


def session(desk, rows, folder, grants, late=True):
    access = rights.decide(desk.policy, "User_3", rights.HANDLE, rows)
    start = breach.due(rights.view(rows, access))
    ledger = service89.Ledger(folder / "log.jsonl")
    fixed = breach.Fixed(folder / "fixed.json")
    clock = lambda: start + (1 if late else -1)  # noqa: E731
    return service.Session(desk, {"C1": rows}, ledger, None, grants, fixed, clock)


def ask(s, code):
    return s.ask("User_3", rights.HANDLE, "C1", ASK.format(int(code[1:])))


def test_nobody_hears_anything_by_default(desk, rows, tmp_path):
    form = breach.propose(desk.policy)
    assert not any(form.rules.values())
    for grants in (
        breach.NONE,
        form,
        breach.approve(form),
        replace(granted(desk.policy, "R07"), approved="x"),
    ):
        text = ask(session(closed(desk), rows, tmp_path, grants), "R07")["text"]
        assert not any("Bộ kiểm" in t for t in text)


def test_an_approval_belongs_to_one_policy_and_one_purpose(desk, rows):
    g = granted(desk.policy, "R07")
    access = rights.decide(desk.policy, "User_3", rights.HANDLE, rows)
    assert g.allows(desk.policy, access, "R07") and not g.allows(desk.policy, access, "R05")
    assert not g.allows(replace(desk.policy, external=not desk.policy.external), access, "R07")
    assert not g.allows(desk.policy, replace(access, purpose=rights.AUDIT), "R07")
    wider = replace(g, rules={r: k | {"R05"} for r, k in g.rules.items()})
    assert not wider.allows(desk.policy, access, "R05")


def test_a_grant_file_is_checked(desk):
    good = breach.dump(granted(desk.policy, "R07"))
    assert breach.dump(breach.load(json.loads(json.dumps(good)))) == good
    role = next(iter(good["rules"]))
    for bad in (
        {**good, "extra": 1},
        {**good, "quiet": "no"},
        {**good, "rules": {role: ["R06"]}},
        {**good, "rules": {role: "R07"}},
    ):
        with pytest.raises(ValueError):
            breach.load(bad)


def test_the_answer_comes_late_and_never_changes(desk, rows, tmp_path):
    grants, blind = granted(desk.policy, "R05", "R07"), closed(desk)
    early = ask(session(blind, rows, tmp_path, grants, late=False), "R07")["text"]
    assert early[-1] == breach.waiting("R07")
    said = ask(session(blind, rows, tmp_path, grants), "R07")["text"][-1]
    assert said in {breach.say("R07", m) for m in (breach.FOUND, breach.CLEAR, breach.SILENT)}
    access = rights.decide(desk.policy, "User_3", rights.HANDLE, rows)
    changed = [r for r in rows if access.sees(r)]
    assert ask(session(blind, changed, tmp_path, grants), "R07")["text"][-1] == said


def test_the_due_date_ignores_what_is_hidden(desk, rows):
    access = rights.decide(desk.policy, "User_3", rights.HANDLE, rows)
    alone = [r for r in rows if access.sees(r)]
    assert breach.due(rights.view(rows, access)) == breach.due(alone)
    end = breach.due(alone)
    late = {**rows[-1], "time:timestamp": "2030-01-01T00:00:00+00:00"}
    assert breach.until([*rows, late], end) == breach.until(rows, end)


def test_neither_packet_nor_access_log_holds_the_answer(desk, rows, tmp_path):
    blind = closed(desk)
    with_bit = session(blind, rows, tmp_path, granted(desk.policy, "R07"))
    answer = ask(with_bit, "R07")
    plain = session(blind, rows, tmp_path / "x", breach.NONE) if (tmp_path / "x").mkdir() is None else None
    assert ask(plain, "R07")["packet"] == answer["packet"]
    lines = (tmp_path / "log.jsonl").read_text(encoding="utf-8")
    assert not any(f': "{m}"' in lines for m in (breach.FOUND, breach.CLEAR, breach.SILENT))
    assert '"breach": "R07"' in lines


def test_questions_without_a_rule_get_no_extra_line(desk, rows, tmp_path):
    s = session(closed(desk), rows, tmp_path, granted(desk.policy, *("R05", "R07")))
    for text in ("Hồ sơ này có vấn đề gì, xem gì trước?", "Ai đã duyệt?"):
        got = s.ask("User_3", rights.HANDLE, "C1", text)["text"]
        assert got and not any("Bộ kiểm" in t for t in got)


def test_a_withheld_event_is_not_told_as_a_sign_of_a_violation(desk, rows):
    """The direct check fails on every view that lacks the needed event. That is no evidence."""
    blind = closed(desk)
    sight = blind.look(rows, rights.decide(desk.policy, "User_3", rights.HANDLE, rows))
    unseen = [k for k, f in sight.judged.items() if f.visible == NO and not f.sight.satisfied]
    assert unseen
    assert not any(service.RECORDED in str(blind.packet(sight, k)) for k in unseen)


def test_the_audit_replays_every_breach_answer(desk, rows, tmp_path):
    g = granted(desk.policy, "R07")
    s = session(closed(desk), rows, tmp_path, g)
    ask(s, "R07")
    policies = {rights.version(desk.policy): desk.policy}
    lines, cases = s.ledger.lines(), {"C1": rows}
    fine = service.audit(lines, policies, cases, {breach.version(g): g})
    assert not any(fine[k] for k in service.PROBLEMS)
    early = [{**x, "time": x["time"] // 10**6} for x in lines]
    assert service.audit(early, policies, cases, {breach.version(g): g})["breaches"]
    for grants in ({}, {breach.version(g): breach.approve(replace(g, rules={}))}):
        assert service.audit(lines, policies, cases, grants)["breaches"]


def test_quiet_grants_merge_two_messages():
    assert breach.hushed(breach.FOUND) == breach.FOUND
    assert breach.hushed(breach.CLEAR) == breach.hushed(breach.SILENT) == breach.QUIET
    said = [breach.message(v) for v in (NO, YES, OFF, UNK)]
    assert said == [breach.FOUND, breach.CLEAR, breach.CLEAR, breach.SILENT]


def test_an_unconfirmed_reading_is_named_with_the_breach():
    assert "online" in breach.say("R07", breach.FOUND) and "online" not in breach.say("R07", breach.CLEAR)


def test_hidden_events_cannot_change_a_byte_of_the_own_answer(desk, rows):
    access = rights.decide(desk.policy, "User_3", rights.HANDLE, rows)

    def everything(log):
        sight = desk.look(log, access)
        return json.dumps([desk.overview(sight), *(desk.packet(sight, k) for k in sight.levels)])

    base, seen = everything(rows), [r for r in rows if access.sees(r)]
    assert everything(seen) == base
    assert everything([r for r in rows if access.sees(r) or r[ACT][0] != "O"]) == base
