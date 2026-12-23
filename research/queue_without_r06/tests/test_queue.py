from types import SimpleNamespace

from research.queue_without_r06.__main__ import APART, Desk
from v90 import service
from v90.base import ask, explain
from v90.base.gate import CONCLUDED, OPEN, SCORED
from v90.core.graph import CODES
from v90.logic.assumptions import NO, UNK


def seen(level):
    levels = {k: level(k) for k in CODES}
    return service.Sight(*[None] * 8)._replace(levels=levels, judged={k: k for k in CODES})


def desk(kind):
    out = object.__new__(kind)
    out.release = SimpleNamespace(probability=lambda f: {NO: 0.9 if f == "R06" else 0.1})
    return out


def test_r06_is_neither_counted_nor_ranked_and_the_reader_is_told():
    sight = seen(lambda k: (OPEN, UNK, None))
    before, after = (desk(k).overview(sight)["facts"] for k in (service.Desk, Desk))
    assert "R06" in before["first"] and "R06" not in after["first"]
    assert after["counts"].startswith(f"{len(SCORED)} kiểm tra") and APART in after["scope"]


def test_every_other_rule_is_reported_as_before():
    sight = seen(lambda k: (CONCLUDED, NO, None) if k in ("R07", "R12") else (OPEN, UNK, None))
    before, after = (desk(k).overview(sight) for k in (service.Desk, Desk))
    assert before["facts"]["failed"] == after["facts"]["failed"]
    assert explain.check(explain.narrate(after, ask.OVERVIEW), after, ask.OVERVIEW) == []


def test_the_command_uses_the_new_desk(monkeypatch):
    from research.queue_without_r06 import __main__ as here
    from v90 import __main__ as command

    monkeypatch.setattr(service, "Desk", service.Desk)
    monkeypatch.setattr(command, "main", lambda: 7)
    assert here.main() == 7 and service.Desk is Desk
