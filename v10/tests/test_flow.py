"""Through the commands a person types: a question of business, the law, a form, a case, the next step.

Nothing here is real. The replies of the model are written in this file and replayed, the case is
synthetic, and the approvals are given by the test. No model is called and no real form is touched.
"""

import json

import pytest

from lawkg import review, source
from lawkg.tests import test_join
from lawkg.tests.test_pipeline import LINK8, NORMS, option
from lawkg.tests.test_pipeline import event as link
from v10 import __main__ as cli
from v10 import cases, desk, fields, study
from v10.tests.test_actions import ONLINE, ONLINE_ONLY, SENT, changed
from v10.tests.test_find import Model
from v90 import __main__ as v90
from v90 import facts
from v90.base.tests.conftest import loan
from v90.core.graph import CREATE, key
from v90.tests.conftest import flat_gate

QUESTION = "Khách phải nhận được gì trước khi ký?"  # no article number
SEES_ALL, SELLER = ("User_9", "audit"), ("User_2", "handle")
RULE = "Art5(1).N1.Q1"
WORDS = "provide the consumer with the information needed to compare different offers"
UNSEEN = "đủ nội dung mà luật liệt kê"
FOUND = (
    {"terms": ["information to the consumer before the credit agreement", "compare different offers"]},
    {"picks": [{"unit": "Art5(1)", "role": "main", "quote": WORDS}]},
)


def _drafting(support="partial"):
    links = [{"activity": a, "support": support} for a in (SENT, ONLINE)]
    unseen = [] if support == "direct" else [UNSEEN]
    shown = {"claims": ["đã gửi", UNSEEN], "links": links, "unseen": unseen}
    signed = {
        "claims": ["đã nhận offer"],
        "links": [{"activity": "O_Accepted", "support": "direct"}],
        "unseen": [],
    }
    events = [
        link(
            "Art5(1).N1.E1", option(SENT, ONLINE, gap="không thấy nội dung"), missing="bản thông tin đã gửi"
        ),
        link("Art5(1).N1.E2", option("O_Accepted")),
    ]
    open_ = [
        {"axis": axis, "choice": choice, "words": "In good time", "why": "luật không nói rõ"}
        for axis, choice in (("activity", ONLINE), ("instant", ""))
    ]
    return (
        {"norms": [test_join.NORM]},
        {"events": events},
        {"Art5(1).N1.E1": shown, "Art5(1).N1.E2": signed},
        {"open": open_},
    )


def _renamed(row, case):
    return row | {k: f"{case}-{row[k]}" for k in ("EventID", "OfferID") if row.get(k)}


class Bench:
    """One person at the command line, with a home folder of their own."""

    def __init__(self, tmp_path, monkeypatch, capsys, world, policy):
        self.capsys, self.monkeypatch, self.world = capsys, monkeypatch, world
        monkeypatch.setattr(cli, "RESULTS", tmp_path)
        for name in ("DRAFT", "FORM", "GRAPH", "ANSWERS", "MODEL"):
            monkeypatch.setattr(cli, name, tmp_path / getattr(cli, name).name)
        monkeypatch.setattr(review, "RESULTS", tmp_path / "lawkg")
        monkeypatch.setattr(cases, "release", lambda: flat_gate(0.3))
        monkeypatch.setattr(v90, "_policy", lambda path: policy)
        monkeypatch.setattr(v90, "LEDGER", tmp_path / "access.jsonl")
        # These tests are about the work, so the table grants what v10.1 granted to everybody.
        monkeypatch.setattr(cli, "FIELDS", tmp_path / "fields.json")
        cli._write(cli.FIELDS, fields.dump(fields.approve(fields.propose(policy))))
        self.case(loan())

    def case(self, rows):
        # The synthetic loans all use the same numbers; in a real log no two loans share an offer.
        rest = {c: [_renamed(r, c) for r in rs] for c, rs in self.world.base.clean.items()}
        base = self.world.base._replace(clean={**rest, key("C"): rows})
        self.monkeypatch.setattr(facts, "dev", lambda: self.world._replace(base=base))

    def say(self, *argv, replies=()):
        model = Model(*replies)
        model.used = len(replies)
        self.monkeypatch.setattr(cli, "_client", lambda args: model)
        assert cli.main(list(argv)) == 0
        return self.capsys.readouterr().out.strip().splitlines()

    def next(self, *more, who=SEES_ALL):
        return self.say("next", "--person", who[0], "--purpose", who[1], "--case", "C", *more)

    def form(self):
        return json.loads(cli.FORM.read_text(encoding="utf-8"))

    def decide(self, **decisions):
        """Fills in the form as a person would, by what each line is."""
        form = self.form()
        form["reviewer"] = "người duyệt giả lập"
        for name, x in form["items"].items():
            what = {
                "rule": name,
                "reading": f"{x.get('axis')} {x.get('choice')}".strip(),
                "exception": f"{x.get('source')}{x.get('point')}",
            }[x["type"]]
            x["decision"] = decisions.get(what, x["decision"])
        cli._write(cli.FORM, form)


@pytest.fixture
def bench(tmp_path, monkeypatch, capsys, world, policy):
    return Bench(tmp_path, monkeypatch, capsys, world, policy)


@pytest.fixture
def studied(bench):
    bench.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *_drafting()))
    return bench


ACCEPT = {RULE: "có", f"activity {ONLINE}": "có"}


def test_from_a_question_without_an_article_to_the_document_and_the_end(bench):
    found = bench.say("find", QUESTION, "--confirm-external", replies=FOUND)
    assert found[0].startswith(f"Art5(1) main {WORDS}")
    assert any("Art2(2)" in x for x in found[1:])  # an exception Article 5 never cites
    assert any("dẫn tới khoản này" in x for x in found)

    bench.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *_drafting()))
    items = bench.form()["items"]
    assert items[RULE]["quote"] == test_join.QUOTE and items[RULE]["claims"] == [UNSEEN]
    assert not any(x["decision"] for x in items.values())

    bench.case(changed(**ONLINE_ONLY))
    assert "Offer chỉ gửi bằng kênh online" in bench.next("--rule", "R07")[0]
    bench.decide(**ACCEPT)
    assert "đang chờ trả lời" in bench.next("--rule", "R07")[0]
    assert bench.say("questions")[0].startswith("Q1:")
    bench.say("answer", "Q1", "--say", "có", "--person", "người phụ trách giả lập")
    (proof,) = bench.next("--rule", "R07")
    assert proof.startswith("[R07] Xem tài liệu: bản thông tin đã gửi") and UNSEEN in proof
    assert bench.next("--rule", "R07", "--have", "R07") == [desk.DONE]
    assert proof in bench.next() and proof not in bench.next("--have", "R07")  # and for the whole case


def test_before_anybody_approves_nothing_from_the_draft_is_used(studied):
    assert studied.next("--rule", "R07") == [desk.UNKNOWN_PROOF.format(rules="R07")]
    studied.decide(**{RULE: "không"})
    assert studied.next("--rule", "R07") == [desk.UNKNOWN_PROOF.format(rules="R07")]
    studied.decide(**{f"activity {ONLINE}": "có"})  # a reading of a refused rule
    assert studied.next("--rule", "R07") == [desk.UNKNOWN_PROOF.format(rules="R07")]


def test_a_withdrawn_approval_takes_its_answer_with_it(studied):
    at = next(r["time:timestamp"] for r in loan() if r["concept:name"] == SENT)
    studied.case(changed(O_Accepted={"time:timestamp": at}))
    studied.decide(**ACCEPT, instant="có")
    own = next(n for n, x in studied.form()["items"].items() if x.get("axis") == "instant")
    assert "Hỏi người phụ trách" in studied.next("--rule", "R07")[0]
    studied.say("answer", own, "--say", "có", "--person", "người phụ trách giả lập")
    assert "Xem tài liệu" in studied.next("--rule", "R07")[0]
    studied.decide(instant="")
    first, *rest = studied.next("--rule", "R07")
    assert "Xác minh thời điểm" in first and any("Phiếu duyệt chưa có quyết định" in x for x in rest)
    studied.decide(instant="có")  # approved again: the old answer stays dead
    assert "Hỏi người phụ trách" in studied.next("--rule", "R07")[0]
    studied.decide(instant="không")
    assert len(studied.next("--rule", "R07")) == 1


@pytest.mark.parametrize("change", ["version", "law"])
def test_a_new_version_or_a_new_text_needs_a_new_approval(studied, monkeypatch, change):
    studied.decide(**ACCEPT)
    assert "Xem tài liệu" in studied.next("--rule", "R07")[0]
    if change == "version":
        monkeypatch.setattr(study, "VERSION", "10.x")
    else:
        monkeypatch.setattr(study.review, "text_sha", lambda path: "another text")
        with pytest.raises(SystemExit, match="Văn bản luật đã đổi"):
            studied.next("--rule", "R07")
        state = json.loads(cli.DRAFT.read_text(encoding="utf-8"))
        cli._write(cli.DRAFT, state | {"source": "another text"})  # drafted again, with the same words
    assert studied.next("--rule", "R07") == [desk.UNKNOWN_PROOF.format(rules="R07")]
    studied.say("law")
    assert not any(x["decision"] == "có" and x["type"] == "rule" for x in studied.form()["items"].values())


def test_a_form_whose_words_were_edited_is_refused(studied):
    studied.decide(**ACCEPT)
    form = studied.form()
    form["items"][RULE]["quote"] = "the bank may do as it likes"
    cli._write(cli.FORM, form)
    with pytest.raises(SystemExit, match="câu chữ"):
        studied.next("--rule", "R07")


@pytest.mark.parametrize(
    ("amount", "says"),
    [(90000.0, "Có thể nằm ngoài phạm vi"), (9000.0, "Xem tài liệu"), (None, "Xem tài liệu")],
)
def test_an_exception_applies_does_not_or_is_open(studied, amount, says):
    studied.decide(**ACCEPT, **{"Art2(2)(c)": "có"})
    studied.case(changed(**{CREATE: {"OfferedAmount": amount}}))
    one, whole = studied.next("--rule", "R07"), studied.next()
    assert one[0].split("] ")[1].startswith(says)
    assert any("R07" in x and says in x for x in whole)
    assert any("Trước hết xem Art5(1)" in x for x in one) is (amount is None)


def test_what_is_hidden_from_a_person_never_shows_in_the_reply(studied, policy):
    """Same visible part, other hidden facts: the same words, for one rule and for the whole case."""
    studied.decide(**ACCEPT, **{"Art2(2)(c)": "có"})
    kept = {r["concept:name"] for r in loan()} - policy.roles["VT1"]
    before = studied.next(who=SELLER), studied.next("--rule", "R07", who=SELLER)
    assert "O_Accepted" in kept and "Chuyển cho vai trò" in before[1][0]
    for other in ({a: None for a in kept - {"A_Create Application"}}, {"O_Accepted": {"OfferID": "Z"}}):
        studied.case(changed(**other))
        assert (studied.next(who=SELLER), studied.next("--rule", "R07", who=SELLER)) == before


@pytest.mark.parametrize(
    ("support", "document", "says"),
    [("direct", False, ""), ("partial", True, UNSEEN), ("uncertain", True, "Xác nhận luôn")],
)
def test_how_well_the_log_shows_a_claim_changes_the_request(bench, support, document, says):
    bench.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *_drafting(support)))
    assert (bench.form()["items"][RULE]["disputed"] != []) is (support == "uncertain")
    bench.decide(**ACCEPT)
    (said,) = bench.next("--rule", "R07")
    assert ("Xem tài liệu" in said) is document and says in said


def test_a_step_no_activity_shows_is_asked_for_as_a_document(bench):
    drafting = list(_drafting())
    drafting[1] = {
        "events": [link("Art5(1).N1.E1", missing="bản thông tin đã gửi"), drafting[1]["events"][1]]
    }
    drafting[2] = {"Art5(1).N1.E2": drafting[2]["Art5(1).N1.E2"]}
    bench.say("study", QUESTION, "--confirm-external", replies=(*FOUND, *drafting[:3], {"open": []}))
    bench.decide(**{RULE: "có"})
    (said,) = bench.next("--rule", RULE)
    assert "Nhật ký không ghi bước này" in said and "bản thông tin đã gửi" in said
    bench.case(changed(O_Accepted=None, A_Pending=None))
    assert bench.next("--rule", RULE) == [desk.DONE]  # nothing calls for it yet


# --- a second duty, with another kind of evidence: the value on a record ------------------


@pytest.fixture
def scored(bench):
    """Article 8(1). The order is drafted, the link to CreditScore is written by hand in fields.json."""
    replies = ({"norms": [NORMS["Art8(1)"]]}, LINK8)
    drafted = {"Art8(1)": study.extract.draft(Model(*replies), "Art8(1)")}
    cli._write(cli.DRAFT, {"source": review.text_sha(source.POLICY), "clauses": drafted})
    bench.say("law")
    items = bench.form()["items"]
    bench.name = next(
        n for n, x in items.items() if x.get("link") == study.HAND and "O_Accepted" in x["rule"]["trigger"]
    )
    assert items[bench.name]["rule"]["field"] == "CreditScore"
    return bench


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({}, "Xem tài liệu"),
        ({CREATE: {"CreditScore": 0.0}}, "Đối chiếu chứng từ"),
        ({CREATE: {"CreditScore": None}}, "Đối chiếu bản ghi O_Create Offer"),
        ({CREATE: None}, "Tìm bản ghi O_Create Offer"),
        ({"O_Accepted": None, "A_Pending": None}, desk.DONE),
        ({CREATE: {"OfferedAmount": 100.0}}, "Có thể nằm ngoài phạm vi"),
    ],
    ids=["shown", "not shown", "missing value", "missing record", "nothing signed", "outside the law"],
)
def test_the_duty_to_assess_is_checked_on_a_recorded_value(scored, change, says):
    with pytest.raises(SystemExit, match="Không có kiểm tra"):
        scored.next("--rule", scored.name)  # nobody approved it yet
    scored.decide(**{scored.name: "có", "zero": "không", "Art2(2)(c)": "có"})
    scored.case(changed(**change))
    assert says in scored.next("--rule", scored.name)[0]


def test_zero_may_mean_not_filled_in_if_a_person_says_so(scored):
    scored.case(changed(**{CREATE: {"CreditScore": 0.0}}))
    scored.decide(**{scored.name: "có", "zero": "có"})
    assert "Giá trị 0 nghĩa là chưa ghi" in scored.next("--rule", scored.name)[0]
    asked = next(
        n for n, x in scored.form()["items"].items() if x.get("axis") == "zero" and x["of"] == scored.name
    )
    scored.say("answer", asked, "--say", "có", "--person", "người phụ trách giả lập")
    assert "Đối chiếu bản ghi O_Create Offer" in scored.next("--rule", scored.name)[0]
