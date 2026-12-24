"""Loans that are not the dev cases, through the same screen, each data set in a folder of its own."""

import csv
import json

import pytest

from v10 import __main__ as cli
from v10 import dataset, fields, intake
from v10.tests.test_flow import bench, studied  # noqa: F401 - shared fixtures
from v10.tests.test_objects_and_time import accepted, made, sent
from v90 import facts
from v90.base import rights
from v90.base.tests.conftest import loan
from v90.core.graph import ACT, CASE, LIFE, TIME

COLUMNS = (*dataset.REQUIRED, *dataset.OPTIONAL)


def table(tmp_path, name, rows, columns=COLUMNS):
    path = tmp_path / name
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns, extrasaction="ignore")
        w.writeheader()
        w.writerows([{k: "" if v is None else v for k, v in r.items()} for r in rows])
    return path


def case(name, rows=None):
    return [r | {CASE: name} for r in rows or loan()]


@pytest.fixture
def home(studied, tmp_path, monkeypatch, world):  # noqa: F811
    """The dev cases may not be opened while loans of another source are asked about."""
    monkeypatch.setattr(facts, "dev", lambda: world)
    studied.say("model")
    monkeypatch.setattr(facts, "dev", lambda: pytest.fail("the dev cases were read"))
    return studied


def taken(home, tmp_path, name, rows, policy, **more):
    folder = tmp_path / name
    home.say(
        "cases", str(table(tmp_path, f"{name}.csv", rows, **more)), "--data", str(folder), "--source", name
    )
    cli._write(folder / "policy.json", rights.dump(policy))
    cli._write(folder / "fields.json", fields.dump(fields.approve(fields.propose(policy))))
    return folder


def ask(home, folder, name="L1", *more, who=("User_9", "audit")):
    return home.say(
        "next", "--data", str(folder), "--person", who[0], "--purpose", who[1], "--case", name, *more
    )


def test_a_loan_of_another_source_gets_the_same_answer_as_on_dev(home, tmp_path, policy, monkeypatch, world):
    folder = taken(home, tmp_path, "bank", case("L1"), policy)
    lines = ask(home, folder)
    home.case(loan())
    assert lines == home.next()


def test_two_sources_with_the_same_case_number_stay_apart(home, tmp_path, policy):
    other = [r for r in loan() if not r[ACT].startswith("O_Sent")]
    a = taken(home, tmp_path, "a", case("L1"), policy)
    b = taken(home, tmp_path, "b", case("L1", other), policy)
    first = ask(home, a, "L1", "--rule", "R07")
    assert ask(home, b, "L1", "--rule", "R07") != first
    assert ask(home, a, "L1", "--rule", "R07") == first
    home.say("answer", "Q1", "--say", "có", "--person", "người phụ trách", "--data", str(a))
    assert (a / "answers.json").exists() and not (b / "answers.json").exists()
    assert (a / "access.jsonl").exists() and (b / "access.jsonl").exists()


def test_an_approval_given_for_one_source_is_none_for_another(home, tmp_path, policy):
    a, b = (taken(home, tmp_path, n, case("L1"), policy) for n in "ab")
    home.say("law", "--data", str(a))
    form = json.loads((a / "review.json").read_text(encoding="utf-8"))
    form["reviewer"] = "người duyệt giả lập"
    form["items"]["Art5(1).N1.Q1"]["decision"] = "có"
    cli._write(a / "review.json", form)
    assert any("Xem tài liệu" in x for x in ask(home, a, "L1", "--rule", "R07"))
    assert not any("Xem tài liệu" in x for x in ask(home, b, "L1", "--rule", "R07"))


@pytest.mark.parametrize("gone", dataset.REQUIRED)
def test_a_file_without_a_column_names_it(tmp_path, gone):
    path = table(tmp_path, "x.csv", case("L1"), [c for c in COLUMNS if c != gone])
    with pytest.raises(ValueError, match=gone.replace("(", r"\(")):
        dataset.read(path, "x")


def test_other_names_can_be_mapped_and_an_odd_map_is_refused(tmp_path):
    rows = [{("Hồ sơ" if k == CASE else k): v for k, v in r.items()} for r in case("L1")]
    path = table(tmp_path, "x.csv", rows, ["Hồ sơ", *(c for c in COLUMNS if c != CASE)])
    assert dataset.read(path, "x", {"Hồ sơ": CASE})["cases"].keys() == {"L1"}
    for odd in ({"Hồ sơ": "nothing"}, {"no such column": CASE}):
        with pytest.raises(ValueError):
            dataset.read(path, "x", odd)


@pytest.mark.parametrize(("name", "text"), [
    ("x.txt", "a"), ("x.csv", ""), ("x.jsonl", "{not json"), ("x.jsonl", "[1]"),
])  # fmt: skip
def test_a_file_of_another_kind_is_refused(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        dataset.read(tmp_path / name, "x")


def test_both_formats_give_the_same_records(tmp_path):
    rows = case("L1")
    path = tmp_path / "x.jsonl"
    path.write_text("\n".join(json.dumps(r, default=str) for r in rows), encoding="utf-8")
    one, two = (dataset.read(path, "x")["cases"], dataset.read(table(tmp_path, "x.csv", rows), "x")["cases"])
    keep = set(dataset.REQUIRED) | {"OfferedAmount"}
    assert [{k: r.get(k) for k in keep} for r in one["L1"]] == [
        {k: r.get(k) for k in keep} for r in two["L1"]
    ]


def test_what_is_wrong_is_reported_and_nothing_is_made_up(tmp_path):
    rows = case("L1", [made("a"), sent("a", **{TIME: ""}), sent("z", 8), accepted("a", OfferID="")])
    odd = [r | {"CreditScore": "abc"} if r[ACT] == "O_Create Offer" else r for r in rows]
    made_ = dataset.read(table(tmp_path, "x.csv", odd), "x")
    assert len(made_["cases"]["L1"]) == 4
    assert {f["what"] for f in made_["faults"]} >= {
        intake.NO_TIME, intake.NO_OFFER, intake.DANGLING, intake.NOT_NUMBER,
    }  # fmt: skip


def test_an_offer_number_two_loans_share_serves_neither(home, tmp_path, policy):
    def parts(n):
        return case(n, [made("a", EventID="a"), sent("a"), accepted("a")])

    folder = taken(home, tmp_path, "s", [*parts("L1"), *case("L2", loan()), *parts("L3")], policy)
    assert any("thuộc offer nào" in x for x in ask(home, folder, "L1", "--rule", "R07"))
    assert not any("thuộc offer nào" in x for x in ask(home, folder, "L2", "--rule", "R07"))
    direct = {n: parts(n) for n in ("L1", "L3")}  # the same through a direct call
    assert all(r["EventID"] != "a" for r in intake.alone("L1", direct))


@pytest.mark.parametrize(("gone", "says"), [
    ("policy.json", "chính sách"), ("fields.json", "quyền theo trường"), ("cases.json", "cases"),
])  # fmt: skip
def test_a_missing_file_is_named(home, tmp_path, policy, gone, says):
    folder = taken(home, tmp_path, "bank", case("L1"), policy)
    (folder / gone).unlink()
    with pytest.raises(SystemExit, match=says):
        ask(home, folder)


def test_an_unknown_case_is_refused_like_any_other(home, tmp_path, policy):
    folder = taken(home, tmp_path, "bank", case("L1"), policy)
    assert ask(home, folder, "nobody") == ask(home, folder, "L1", who=("User_77", "handle"))


def test_an_edited_file_and_a_full_folder_are_refused(home, tmp_path, policy):
    folder = taken(home, tmp_path, "bank", case("L1"), policy)
    with pytest.raises(SystemExit, match="đã có"):
        taken(home, tmp_path, "bank", case("L1"), policy)
    text = (folder / "cases.json").read_text(encoding="utf-8")
    (folder / "cases.json").write_text(text.replace("O_Accepted", "O_Refused"), encoding="utf-8")
    with pytest.raises(SystemExit, match="đã bị sửa"):
        ask(home, folder)


def test_a_new_folder_gets_a_policy_that_grants_nothing_until_signed(home, tmp_path):
    folder = tmp_path / "new"
    home.say("cases", str(table(tmp_path, "n.csv", case("L1"))), "--data", str(folder), "--source", "n")
    home.say("policy", "--data", str(folder))
    home.say("fields", "--data", str(folder))
    seller = ("User_2", "handle")
    assert len(ask(home, folder, who=seller)) == 1
    home.say("policy", "approve", "--data", str(folder))
    home.say("fields", "approve", "--data", str(folder))
    assert len(ask(home, folder, who=seller)) > 1


def test_the_model_file_holds_what_was_learned_on_dev(world, tmp_path):
    from v90 import repair
    from v90.base import facts as old

    clean = world.base.clean
    learned = old.mined(clean), repair.mine(clean.values())
    dataset.save_model(tmp_path / "m.json", *learned, "dev")
    assert dataset.load_model(tmp_path / "m.json") == learned
    assert LIFE in dataset.REQUIRED


@pytest.mark.parametrize("change", [
    lambda t: t.replace("OfferedAmount", "OfferID", 1) if "OfferedAmount" in t else t.replace("EventID", "OfferID", 1),
    lambda t: t.rstrip("\r\n") + ",9\n",
    lambda t: t.rstrip("\r\n").rsplit(",", 1)[0] + "\n",
])  # fmt: skip
def test_a_table_whose_cells_do_not_line_up_is_refused(tmp_path, change):
    path = table(tmp_path, "a.csv", case("L1"))
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")
    with pytest.raises(ValueError, match="cột|ô"):
        dataset.read(path, "bank")


def test_a_field_given_twice_in_one_record_is_refused(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_text('{"OfferID": "A", "OfferID": "B"}', encoding="utf-8")
    with pytest.raises(ValueError, match="hai lần"):
        dataset.read(path, "bank")
