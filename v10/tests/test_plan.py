"""`plan` at the command line: the ranked requests of one loan or a batch, inside the rights."""

import json

import pytest

from v10 import dataset
from v10.tests.test_dataset import case, home, taken  # noqa: F401 - shared fixture
from v10.tests.test_flow import bench, studied  # noqa: F401 - shared fixtures
from v10.tests.test_objects_and_time import accepted, made, sent
from v90.base import rights, service
from v90.base.tests.conftest import loan


def own(name, rows):
    return [
        r | {"case:concept:name": name} | {k: f"{name}-{r[k]}" for k in ("EventID", "OfferID") if r.get(k)}
        for r in rows
    ]


def plan(home, folder, *more, who=("User_9", "audit")):  # noqa: F811
    return home.say("plan", "--data", str(folder), "--person", who[0], "--purpose", who[1], *more)


@pytest.fixture
def two(home, tmp_path, policy):  # noqa: F811
    rows = own("L1", loan()) + own("L2", [made("A"), sent("A"), accepted("A")])
    return taken(home, tmp_path, "bank", rows, policy)


def test_one_loan_and_a_batch_say_what_they_would_close_and_that_it_is_an_estimate(home, two):  # noqa: F811
    one = plan(home, two, "--case", "L1")
    assert "nghĩa vụ còn mở" in one[0] and all("Nếu được đáp ứng đủ" in x for x in one[1:])
    many = plan(home, two, "--batch")
    assert {x.split(":")[0] for x in many[1:]} >= {"L1", "L2"}


def test_the_log_of_a_batch_passes_the_audit_of_v90(home, two, policy):  # noqa: F811
    plan(home, two, "--batch")
    plan(home, two, "--case", "L1", who=("User_77", "handle"))
    lines = service.Ledger(two / "access.jsonl").lines()
    problems = service.audit(lines, {rights.version(policy): policy}, dataset.load(two)["cases"])
    assert not any(problems.values()), problems


def test_a_quarantined_loan_is_named_and_logged_like_an_answer(home, tmp_path, policy):  # noqa: F811
    rows = own("L1", loan())
    folder = taken(home, tmp_path, "odd", [*rows, rows[0] | {"EventID": ""}, *own("L2", loan())], policy)
    path = folder / "cases.json"
    made_ = json.loads(path.read_text(encoding="utf-8"))
    made_["cases"]["L1"][3]["case:concept:name"] = "L9"  # a record of another loan among its records
    made_["digest"] = dataset.key(made_["cases"])
    path.write_text(json.dumps(made_), encoding="utf-8")
    assert any("cách ly" in x for x in plan(home, folder, "--case", "L1"))
    assert any(x.startswith("L1: ") and "cách ly" in x for x in plan(home, folder, "--batch"))
    home.say("next", "--data", str(folder), "--person", "User_9", "--purpose", "audit", "--case", "L1")
    lines = service.Ledger(folder / "access.jsonl").lines()
    problems = service.audit(lines, {rights.version(policy): policy}, dataset.load(folder)["cases"])
    assert not any(problems.values()), problems


def test_a_batch_passes_over_loans_of_others_without_a_word(home, two):  # noqa: F811
    text = plan(home, two, "--batch", who=("User_77", "handle"))
    assert (
        text
        == plan(home, two, "--case", "L1", who=("User_77", "handle"))
        == plan(home, two, "--case", "none")
    )
    assert not any("L2" in x for x in plan(home, two, "--batch", who=("User_3", "handle")))


def test_costs_and_budget_come_from_the_command_line(home, two, tmp_path):  # noqa: F811
    path = tmp_path / "costs.json"
    path.write_text(json.dumps({"content": 50}), encoding="utf-8")
    assert (
        plan(home, two, "--case", "L1", "--costs", str(path), "--budget", "10")[-1] == "Dừng: hết ngân sách."
    )
    path.write_text('{"content": 0}', encoding="utf-8")
    with pytest.raises(SystemExit, match="số dương"):
        plan(home, two, "--case", "L1", "--costs", str(path))


def test_the_text_goes_to_a_new_file_only(home, two, tmp_path):  # noqa: F811
    out = tmp_path / "plan.txt"
    text = plan(home, two, "--case", "L1", "--out", str(out))
    assert out.read_text(encoding="utf-8").splitlines() == text
    with pytest.raises(SystemExit, match="đã có"):
        plan(home, two, "--case", "L1", "--out", str(out))


@pytest.mark.parametrize("more", [(), ("--case", "L1", "--batch"), ("--batch", "--have", "R07")])
def test_an_unclear_request_is_refused(home, two, more):  # noqa: F811
    with pytest.raises(SystemExit):
        plan(home, two, *more)


def test_loans_of_one_source_do_not_mix_with_another(home, two, tmp_path, policy):  # noqa: F811
    other = taken(home, tmp_path, "other", case("L1", [made("Z")]), policy)
    assert plan(home, two, "--case", "L1") != plan(home, other, "--case", "L1")


def test_the_log_of_one_loan_in_a_batch_tells_nothing_of_the_others(home, tmp_path, policy):  # noqa: F811
    first, found = own("L1", loan()), []
    for name, other in (("a", loan()), ("b", [made("A"), sent("A"), accepted("A")])):
        folder = taken(home, tmp_path, name, first + own("L2", other), policy)
        plan(home, folder, "--batch")
        lines = service.Ledger(folder / "access.jsonl").lines()
        found.append([x["detail"] for x in lines if x["case"] == "L1"])
    assert found[0] == found[1]


def test_the_form_and_the_graph_of_a_source_stay_in_its_folder(home, two, tmp_path, monkeypatch):  # noqa: F811
    from v10 import __main__ as cli

    before = cli.GRAPH.read_bytes() if cli.GRAPH.exists() else None
    home.say("law", "--data", str(two))
    assert (cli.GRAPH.read_bytes() if cli.GRAPH.exists() else None) == before
    token = cli.DATA.set(two)
    try:
        homes = set()
        for folder in (tmp_path / "x" / "law", tmp_path / "y" / "law"):
            folder.mkdir(parents=True)
            monkeypatch.setattr(
                cli.source, "imported", lambda folder=folder: type("L", (), {"folder": folder})
            )
            homes.add(cli._own(cli.FORM))
            monkeypatch.chdir(folder)
            monkeypatch.setattr(cli.source, "imported", lambda: type("L", (), {"folder": cli.Path(".")}))
            homes.add(cli._own(cli.FORM))
        assert len(homes) == 2 and two / "review.json" not in homes
    finally:
        cli.DATA.reset(token)
