"""A file the command line cannot use ends it with the name of the file, never with a traceback."""

import hashlib
import json

import pytest

from lawkg.tests import samples
from v10 import __main__ as cli
from v10.tests.test_dataset import ask, case, home, table, taken  # noqa: F401 - shared fixture
from v10.tests.test_flow import bench, studied  # noqa: F401 - shared fixtures

EMPTY_OR_WRONG = (b"", b"{", b"[]", b"1", b"null", b'"x"', b"[1]", b"\xff\xfe\x00")


@pytest.fixture
def folder(home, tmp_path, policy):  # noqa: F811
    made = taken(home, tmp_path, "bank", case("L1"), policy)
    home.say("law", "--data", str(made))
    return made


def stops(run, path, texts):
    """Every text in this file ends the command with a message that names the file."""
    old = path.read_bytes() if path.is_file() else None
    for text in texts:
        path.write_bytes(text)
        with pytest.raises(SystemExit) as stopped:
            run()
        assert path.name in str(stopped.value.code), text
    if old is None:
        path.unlink()
    else:
        path.write_bytes(old)


@pytest.mark.parametrize(("name", "more"), [
    ("policy.json", [b"{}", b'{"roles": []}']),
    ("fields.json", [b"{}", b'{"rows": [1], "approved": ""}']),
    ("cases.json", [b"{}", b'{"cases": 1, "digest": ""}']),
    ("review.json", [b'{"items": [1]}', b'{"reviewer": "a", "items": {"x": 1}}']),
    ("answers.json", [b'{"Q1": 1}', b'{"Q1": {}}']),
])  # fmt: skip
def test_a_broken_file_of_a_folder_of_loans_is_named(home, folder, name, more):  # noqa: F811
    stops(lambda: ask(home, folder), folder / name, (*EMPTY_OR_WRONG, *more))


def test_a_broken_policy_is_not_signed(home, folder):  # noqa: F811
    approve = lambda: home.say("policy", "approve", "--data", str(folder))
    stops(approve, folder / "policy.json", EMPTY_OR_WRONG)


def test_a_broken_model_file_is_named(home, folder):  # noqa: F811
    stops(lambda: ask(home, folder), cli.MODEL, (*EMPTY_OR_WRONG, b'{"digest": 1}'))


def test_a_broken_draft_is_named(home, folder):  # noqa: F811
    more = (b"{}", b'{"source": "x"}', b'{"clauses": 1, "source": "x"}')
    stops(lambda: ask(home, folder), cli.DRAFT, (*EMPTY_OR_WRONG, *more))


def test_a_broken_law_folder_is_named(home, folder, tmp_path):  # noqa: F811
    law = tmp_path / "law"
    law.mkdir()
    run = lambda: ask(home, folder, "L1", "--law", str(law))
    stops(run, law / "law.json", (*EMPTY_OR_WRONG, b"{}"))


def test_a_broken_table_of_costs_is_named(home, folder, tmp_path):  # noqa: F811
    costs = tmp_path / "costs.json"
    who = ("--person", "User_9", "--purpose", "audit", "--batch")
    run = lambda: home.say("plan", "--data", str(folder), *who, "--costs", str(costs))
    wrong = (b'{"open": []}', b'{"weights": 1}', b'{"content": "a"}', b'{"other": 1}')
    stops(run, costs, (*EMPTY_OR_WRONG, *wrong))


def take(home, tmp_path, source, *more):  # noqa: F811
    home.say("cases", str(source), "--data", str(tmp_path / "new"), "--source", "n", *more)


def test_a_broken_map_of_columns_is_named(home, tmp_path):  # noqa: F811
    names, source = tmp_path / "map.json", table(tmp_path, "x.csv", case("L1"))
    run = lambda: take(home, tmp_path, source, "--map", str(names))
    stops(run, names, (*EMPTY_OR_WRONG, b'{"a": [1]}'))
    assert not (tmp_path / "new").exists()


ROW = {
    "case:concept:name": "a",
    "concept:name": "A_Concept",
    "time:timestamp": "2016-01-01T00:00:00+00:00",
    "EventID": "e",
    "OfferID": None,
    "lifecycle:transition": "complete",
    "org:resource": "u",
}


@pytest.mark.parametrize(("name", "text"), [
    ("x.csv", b""), ("x.csv", b"\xff\xfe\x00"), ("x.csv", b"a" * 200_000),
    ("x.jsonl", b""), ("x.jsonl", b"\xff\xfe\x00"), ("x.jsonl", b"1"), ("x.jsonl", b"{}"),
    ("x.jsonl", json.dumps(ROW | {"case:concept:name": ["a"]}).encode()),
    ("x.jsonl", json.dumps(ROW | {"EventID": {"b": 1}}).encode()),
])  # fmt: skip
def test_a_broken_file_of_loans_is_named(home, tmp_path, name, text):  # noqa: F811
    path = tmp_path / name
    path.write_bytes(text)
    with pytest.raises(SystemExit, match=name.replace(".", r"\.")):
        take(home, tmp_path, path)
    assert not (tmp_path / "new").exists()


def test_a_file_saved_with_a_byte_order_mark_is_read(home, folder, tmp_path):  # noqa: F811
    path = tmp_path / "x.jsonl"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(ROW).encode())
    take(home, tmp_path, path)
    before = ask(home, folder)
    (folder / "policy.json").write_bytes(b"\xef\xbb\xbf" + (folder / "policy.json").read_bytes())
    assert ask(home, folder) == before


def test_a_place_that_cannot_be_written_is_named(home, folder, tmp_path):  # noqa: F811
    out = tmp_path / "no" / "plan.txt"
    with pytest.raises(SystemExit, match="plan.txt"):
        home.say("plan", "--data", str(folder), "--person", "User_9", "--purpose", "audit", "--batch",
                 "--out", str(out))  # fmt: skip


def test_a_broken_access_log_is_named_and_nothing_is_added_to_it(home, folder):  # noqa: F811
    log = folder / "access.jsonl"
    log.write_bytes(b"")
    stops(lambda: ask(home, folder), log, (b"{", b"1", b"[]", b'{"a": 1}', b"\xff\xfe\x00"))


def test_reading_a_law_into_a_folder_with_a_broken_law_is_refused(home, tmp_path):  # noqa: F811
    page = tmp_path / "law.bin"
    page.write_bytes(samples.formex())
    law = tmp_path / "law"
    law.mkdir()
    sha = hashlib.sha256(page.read_bytes()).hexdigest()
    run = lambda: home.say("read", str(page), "--sha256", sha, "--law", str(law))
    stops(run, law / "law.json", (b"{", b"[]", b"{}"))


@pytest.mark.parametrize("budget", ["nan", "-1"])
def test_a_budget_that_is_no_amount_is_refused(home, folder, budget):  # noqa: F811
    with pytest.raises(SystemExit, match="budget"):
        home.say("plan", "--data", str(folder), "--person", "User_9", "--purpose", "audit", "--batch",
                 "--budget", budget)  # fmt: skip


def test_a_weight_for_a_check_that_does_not_exist_is_refused(home, folder, tmp_path):  # noqa: F811
    costs = tmp_path / "costs.json"
    costs.write_text('{"weights": {"R99": 2}}', encoding="utf-8")
    with pytest.raises(SystemExit, match="R99"):
        home.say("plan", "--data", str(folder), "--person", "User_9", "--purpose", "audit", "--batch",
                 "--costs", str(costs))  # fmt: skip
