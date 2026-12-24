"""From the file of a law to the next step on a case, through the commands a person types (B2, B6).

The law is made up, the case is synthetic and the approvals are given by the test. No model is called and
no real form is touched. The norms come from sentence patterns, so nothing here says how good a model is.
"""

import hashlib
import json

import pytest

from lawkg import review
from lawkg.tests import samples
from v10 import __main__ as cli
from v10 import desk
from v10.tests.test_actions import SENT, changed
from v10.tests.test_flow import bench  # noqa: F401 - shared fixture
from v90.base.tests.conftest import loan

SHEET, FEE = "Art3.N1.Q1", "Art4(1).N1.Q1"
LINKS = [
    {"words": "fee sheet", "options": [{"activities": [SENT], "gap": ""}], "missing": "bảng phí"},
    {"words": "bound by the credit agreement", "options": [{"activities": ["O_Accepted"], "gap": ""}]},
    {"words": "collect a fee", "options": [{"activities": ["O_Returned"], "gap": ""}]},
    {"words": "credit agreement is signed", "options": [{"activities": ["O_Accepted"], "gap": ""}]},
]


class Law:
    """One law in a folder of its own, worked on from the command line."""

    def __init__(self, bench, folder):  # noqa: F811
        self.bench, self.folder = bench, folder
        self.table = folder.parent / "links.json"
        self.table.write_text(json.dumps(LINKS), encoding="utf-8")

    def say(self, *argv):
        return self.bench.say(*argv, "--law", str(self.folder))

    def read(self, data, name="law.bin"):
        path = self.folder.parent / name
        path.write_bytes(data)
        return self.say("read", str(path), "--sha256", hashlib.sha256(data).hexdigest())

    def propose(self):
        return self.say("propose", "--links", str(self.table))

    def file(self, name):
        return json.loads((self.folder / name).read_text(encoding="utf-8"))

    def decide(self, *names, say="có"):
        form = self.file("review.json")
        form["reviewer"] = "người duyệt giả lập"
        for n in names:
            form["items"][n]["decision"] = say
        cli._write(self.folder / "review.json", form)

    def next(self, *more):
        return self.say("next", "--person", "User_9", "--purpose", "audit", "--case", "C", *more)


@pytest.fixture
def law(bench, tmp_path):  # noqa: F811
    return Law(bench, tmp_path / "act")


@pytest.fixture
def ready(law):
    law.read(samples.formex())
    law.propose()
    return law


@pytest.mark.parametrize("make", [samples.formex, samples.xhtml, samples.pdf])
def test_from_the_file_to_the_next_step(law, make):
    assert not law.folder.exists()
    out = law.read(make())
    assert "32099L0001@2099-02-01:en" in out[1] and "chưa ai xác nhận" in out[1]
    law.propose()
    items = law.file("review.json")["items"]
    assert items[SHEET]["quote"].startswith("Before the consumer is bound")
    assert items[SHEET]["link"] == "mẫu câu, không phải LLM"
    assert not any(x["decision"] for x in items.values())

    law.bench.case(changed(**{SENT: None}))
    assert SHEET not in str(law.next())  # nobody has approved it yet
    law.decide(SHEET)
    said = law.next("--rule", SHEET)
    assert said[0].startswith(f"[{SHEET}]") and SENT in said[0]
    law.bench.case(loan())
    assert "bảng phí" in " ".join(law.next("--rule", SHEET)) or law.next("--rule", SHEET) == [desk.DONE]


def test_a_rule_leads_back_to_the_words_the_edition_and_the_approval(ready):
    ready.decide(SHEET)
    told = "\n".join(ready.say("why", SHEET))
    assert "Art3" in told and "32099L0001@2099-02-01:en" in told
    assert ready.file("law.json")["document"]["sha256"] in told
    assert "Before the consumer is bound by the credit agreement" in told
    assert "người duyệt giả lập" in told and "đang dùng: có" in told
    ready.decide(SHEET, say="")
    assert "đang dùng: không" in "\n".join(ready.say("why", SHEET))


def test_the_ban_is_a_rule_and_never_asks_for_the_fee(ready):
    rule = ready.file("review.json")["items"][FEE]["rule"]
    assert rule["ban"] and rule["trigger"] == ["O_Returned"] and rule["needed"] == [["O_Accepted"]]
    ready.decide(FEE)
    ready.bench.case(changed(O_Returned=None))
    assert "O_Returned" not in " ".join(ready.next("--rule", FEE))


def test_a_norm_without_a_rule_is_kept_with_its_reason(ready):
    waits = ready.file("waiting.json")
    assert "Chưa nối" in waits["Art4(2).N1"]["why"] or "không ghi" in waits["Art4(2).N1"]["why"]
    assert waits["Art4(3).N1"]["why"]
    names = {n["id"] for n in ready.file("graph.json")["candidate"]["nodes"]}
    assert set(waits) <= names


def test_the_file_decides_what_is_in_the_graph_and_on_the_form(law):
    """Another file gives another graph, another form and another step."""
    law.read(samples.formex(samples.changed("shall not collect a fee", "shall collect a fee")))
    law.propose()
    items = law.file("review.json")["items"]
    assert not items[FEE]["rule"]["ban"]
    assert (items[FEE]["rule"]["trigger"], items[FEE]["rule"]["needed"]) == (["O_Accepted"], [["O_Returned"]])
    law.decide(FEE)
    law.bench.case(changed(O_Returned=None))
    assert "O_Returned" in " ".join(law.next("--rule", FEE))


def approved(law):
    signed = law.file("graph.json")["verified"]["nodes"]
    return {n["id"] for n in signed if n["label"] == "Rule"}


def test_one_negation_ends_the_approval_of_its_own_rule_only(ready):
    ready.decide(SHEET, FEE)
    ready.say("law")
    assert approved(ready) == {SHEET, FEE}
    ready.read(samples.formex(samples.changed("shall not collect a fee", "shall collect a fee")))
    with_old = ready.say("law")
    assert any("cần soạn lại" in x and "Art4(1)" in x and "Art3" not in x for x in with_old)
    ready.propose()
    assert approved(ready) == {SHEET}


def test_one_point_of_an_exception_ends_only_the_approvals_that_lean_on_it(ready):
    ready.decide(SHEET, FEE)
    ready.read(samples.formex(samples.changed("points (a) and (c) of", "points (a) and (b) of")))
    ready.propose()
    gone = {SHEET, FEE} - approved(ready)
    # The sentence leaves both clauses out for loans to staff, so its words are a ground of both.
    assert gone == {SHEET, FEE}
    ready.decide(SHEET, FEE)
    ready.read(samples.formex(samples.changed("the rate;", "the full rate;", samples.changed(
        "points (a) and (c) of", "points (a) and (b) of"))))  # fmt: skip
    ready.propose()
    assert approved(ready) == {SHEET, FEE}


def test_an_exception_of_the_law_reaches_the_case(ready):
    items = ready.file("review.json")["items"]
    gifts = next(n for n, x in items.items() if x["clause"] == "Art3" and x.get("point") == "(a)")
    ready.decide(SHEET, gifts)
    ready.bench.case(changed(**{SENT: None}))
    assert SENT not in " ".join(ready.next("--rule", SHEET, "--scope", "Art1(2)(a)=ngoài"))
    assert SENT in " ".join(ready.next("--rule", SHEET, "--scope", "Art1(2)(a)=trong"))


def test_nothing_is_taken_from_the_old_files(law, monkeypatch, tmp_path):
    """The old draft, form and answers lie where the old law keeps them, and are never read."""
    review.RESULTS.mkdir(parents=True, exist_ok=True)
    for path in (cli.DRAFT, cli.FORM, cli.ANSWERS, review.RESULTS / "draft.json"):
        path.write_text("not json, so reading it fails", encoding="utf-8")
    law.read(samples.formex())
    with pytest.raises(SystemExit, match="Chạy `propose`"):
        law.say("law")
    law.propose()
    held = json.dumps(law.file("graph.json"))
    assert "Art14" not in held and "2008/48" not in held
    assert all(x["clause"] in ("Art3", "Art4(1)") for x in law.file("review.json")["items"].values())


def test_bad_input_is_named(law, tmp_path):
    with pytest.raises(SystemExit, match="law.json"):
        law.propose()
    law.read(samples.formex())
    with pytest.raises(SystemExit, match=r"không có Art9"):
        law.say("propose", "--clause", "Art9")
    law.table.write_text(json.dumps([{"words": "fee", "options": [{"activities": ["No such"]}]}]))
    with pytest.raises(SystemExit, match="No such"):
        law.propose()
    with pytest.raises(SystemExit, match="không dùng với --law"):
        law.say("dev")
    page = tmp_path / "x.html"
    page.write_text("<html><body>404</body></html>")
    with pytest.raises(SystemExit, match="Không đọc được"):
        law.say("read", str(page))


def test_an_older_edition_is_kept_beside_the_new_one(ready):
    old = ready.file("law.json")["document"]["sha256"]
    ready.read(samples.formex(edition="21000101"))
    assert ready.file(f"law-{old[:12]}.json")["document"]["sha256"] == old
    assert ready.file("law.json")["document"]["edition"] == "2100-01-01"
