from dataclasses import replace

import pytest

from v38 import model as m
from v38.engine import object_panel, sql_panel
from v38.oracle import clean_labels


def event(i, act, owner, terms=12):
    return m.Event(
        i,
        act,
        i * 10**9,
        owner if act == m.CREATE else "e" + str(i),
        None if act == m.CREATE else owner,
        "complete",
        terms if act == m.CREATE else None,
        500 if act == m.CREATE else None,
    )


def fixture():
    return (
        event(0, m.CREATE, "a"),
        event(1, m.CREATED, "a"),
        replace(event(2, m.SENT, "a"), time=4500000000),
        event(3, m.CREATE, "b"),
        event(4, m.CREATED, "b"),
        event(5, m.ACCEPT, "b"),
        event(6, m.CANCEL, "b"),
    )


@pytest.mark.parametrize("rule", ["R05", "R07", "R09", "R16"])
def test_wrong_object(rule):
    rows = fixture()
    assert sql_panel(rows, False)[rule]["status"] == "SATISFIED"
    assert sql_panel(rows, True)[rule]["status"] == "VIOLATION"
    assert object_panel(rows)[rule]["status"] == clean_labels(rows)[rule] == "VIOLATION"


def test_chain_is_global_and_unknown():
    x = fixture()
    assert object_panel(x)["R04"]["status"] == "SATISFIED"
    mixed = (x[0], replace(x[1], time=0), *x[2:])
    assert object_panel(mixed)["R04"]["status"] == "UNKNOWN"


def test_scope_and_counterevidence():
    x = fixture()
    assert object_panel(x)["R18"]["status"] == "SATISFIED"
    assert object_panel(x + (x[0],))["R18"]["status"] == "SATISFIED"
    assert object_panel(x + (replace(x[0], terms=0),))["R18"]["status"] == "CONFLICT"
    assert (
        object_panel((replace(x[0], terms=None), *x[1:]))["R18"]["status"] == "UNKNOWN"
    )
    assert (
        object_panel((replace(x[0], terms=0), *x[1:]))["R18"]["status"] == "VIOLATION"
    )
