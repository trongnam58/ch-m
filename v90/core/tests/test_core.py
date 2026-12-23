"""The benchmark generator and the cohort guards. Synthetic cases only."""

import hashlib

import pytest

from v90.base.tests.conftest import raw

from .. import cohort, damage
from ..graph import ACT, LIFE, TIME

# Digest of the same twelve cases from the generator of v4.0.1 and v5.5, before it was moved here.
ORIGINAL = "3b5dafdb7ab2ba47a5c00c845e352f2a58bcd961734ae577b8dfa6f3f996475b"


def second_offer(rows):
    n = len(rows)
    created = {"EventID": "E20", TIME: "2016-01-05T10:00:00+00:00", "_position": n}
    confirmed = {"EventID": "E21", "OfferID": "E20", TIME: "2016-01-05T11:00:00+00:00", "_position": n + 1}
    return [*rows, {**rows[3], **created}, {**rows[4], **confirmed}]


@pytest.fixture(scope="module")
def logs():
    cases = {f"Application_{i}": raw(f"Application_{i}", MonthlyCost=210.0 if i % 3 else 0.0) for i in range(12)}
    return {c: second_offer(r) if int(c.split("_")[1]) % 2 else r for c, r in cases.items()}


def test_the_benchmark_is_the_one_the_published_numbers_used(logs):
    seen, names = hashlib.sha256(), []
    for name, chosen in damage.scenarios(logs):
        names.append(name)
        seen.update(repr((name, [(c, u, rows) for c, (u, rows) in chosen.items()])).encode())
    assert seen.hexdigest() == ORIGINAL
    assert len(names) == len(set(names)) == 226 and names[0] == "clean"


def test_every_error_family_changes_the_log_in_its_own_way(logs):
    views = dict(damage.scenarios(logs, smoke=True))
    assert len(views) == 1 + len(damage.COMMON) + len(damage.EXTENDED)
    before = {c: rows for c, (_, rows) in views["clean"].items()}

    def pairs(fault):
        return [(before[c], rows) for c, (_, rows) in views[f"{fault}/50/401"].items()]

    assert all(len(new) < len(old) for old, new in pairs("F1"))
    assert all(any(r[LIFE] == "schedule" for r in new) for _, new in pairs("F3"))
    assert all(any(r[TIME] is None for r in new) for _, new in pairs("F4"))
    assert all(len(new) > len(old) for old, new in pairs("F6"))
    calls = [r for _, new in pairs("F12") for r in new if r[ACT] == damage.CALLS[1]]
    assert calls and all(r[TIME] < "2016-01-01" for r in calls)
    for fault in damage.EXTENDED[:5]:
        assert pairs(fault) and all(new != old for old, new in pairs(fault)), fault


def test_a_view_is_named_by_its_events_not_their_order(logs):
    rows = logs["Application_1"]
    assert damage.trace(rows) == damage.trace(rows[::-1]) != damage.trace(rows[1:])


def test_an_unknown_log_is_refused_before_any_event_is_read(tmp_path, monkeypatch):
    other = tmp_path / "events.parquet"
    other.write_bytes(b"not the pinned log")
    monkeypatch.setattr(cohort.pd, "read_parquet", lambda *a, **k: pytest.fail("must not read"))
    with pytest.raises(ValueError, match="Unexpected BPIC2017 source"):
        cohort.select(other, other, "external")
    monkeypatch.setattr(cohort, "DEV", other)
    with pytest.raises(ValueError, match="Dev cohort changed"):
        cohort.dev()


def test_a_changed_reserved_list_stops_the_selection(tmp_path, monkeypatch):
    changed = tmp_path / "reserved.json"
    changed.write_text(cohort.STAMP.read_text(encoding="utf-8").replace("512", "511"), encoding="utf-8")
    monkeypatch.setattr(cohort, "STAMP", changed)
    monkeypatch.setattr(cohort, "digest", lambda path: cohort.EVENTS_SHA)
    monkeypatch.setattr(cohort.pd, "read_parquet", lambda *a, **k: pytest.fail("must not read"))
    with pytest.raises(ValueError, match="reserved commitment"):
        cohort.select("events", "items", "external")
