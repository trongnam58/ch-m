"""The whole path with hand-written replies in place of the model. Nothing is sent."""

import json

import pytest

from lawkg import __main__ as cli
from lawkg import extract, graph, readings, review, source

from .replies import NORMS

BACK, YES = "O_Returned", "O_Accepted"


class Model:
    """Returns each reply in turn and keeps the requests."""

    def __init__(self, *replies):
        self.replies, self.bodies = list(replies), []

    def ask(self, body):
        self.bodies.append(body)
        return {"content": self.replies.pop(0)}


def option(*acts, gap=""):
    return {"activities": list(acts), "gap": gap}


def event(name, *options, missing="hợp đồng"):
    return {"event": name, "options": list(options), "missing": missing}


LINK8 = {
    "events": [
        event("Art8(1).N1.E1", option("W_Validate application", gap="không rõ có xét tín dụng")),
        event("Art8(1).N1.E2", option(BACK), option(YES)),
    ]
}
LINK11 = {"events": [event("Art11(1).N1.E1"), event("Art11(1).N1.E2")]}


def drafted():
    m = Model({"norms": [NORMS["Art8(1)"]]}, LINK8, {"norms": [NORMS["Art11(1)"]]}, LINK11)
    return {n: extract.draft(m, n) for n in ("Art8(1)", "Art11(1)")}


def test_a_refused_norm_goes_back_with_the_reason_and_can_be_repaired():
    bad = NORMS["Art8(1)"] | {"quote": "invented"}
    m = Model({"norms": [bad]}, {"norms": [NORMS["Art8(1)"]]})
    out = extract.norms(m, source.clause("Art8(1)"))
    assert (out["first_try"], out["tries"]) == (False, 2)
    assert "not an exact passage" in m.bodies[1]["messages"][-1]["content"]
    assert out["norms"][0]["problems"] == []


def test_a_norm_that_stays_wrong_is_kept_as_refused_and_never_linked():
    bad = {"norms": [NORMS["Art8(1)"] | {"quote": "invented"}]}
    m = Model(*[bad] * extract.TRIES)
    out = extract.draft(m, "Art8(1)")
    assert out["norms"]["Art8(1).N1"]["problems"]
    assert out["links"] == {} and len(m.bodies) == extract.TRIES
    assert review.every_reading({"Art8(1)": out}) == {}
    assert "Art8(1).N1" not in graph.build({"Art8(1)": out}).node_index()


@pytest.mark.parametrize("reply", [None, {}, {"norms": []}, {"norms": [{"quote": 1}]}])
def test_a_malformed_reply_is_not_a_crash(reply):
    out = extract.norms(Model(*[reply] * extract.TRIES), source.clause("Art8(1)"))
    assert out["norms"] == [] and out["first_try"] is False


def test_a_link_reply_that_skips_an_event_is_refused():
    short = {"events": LINK8["events"][:1]}
    m = Model({"norms": [NORMS["Art8(1)"]]}, *[short] * extract.TRIES)
    assert extract.draft(m, "Art8(1)")["links"] is None


def test_requests_hold_law_and_activity_names_only():
    m = Model({"norms": [NORMS["Art8(1)"]]}, LINK8)
    extract.draft(m, "Art8(1)")
    sent = json.dumps(m.bodies)
    assert "Application_" not in sent and "User_" not in sent
    assert "candidates" not in sent  # the handwritten mapping is not shown to the model


def test_the_graph_joins_law_norm_event_and_activity():
    g = graph.build(drafted())
    assert g.out_edges("Art8(1).N1", "GROUNDED_IN")[0].target == "Art8(1)"
    assert g.out_edges("Art8(1).N1", "BEARER")[0].target == "Concept:creditor"
    assert {e.target for e in g.out_edges("Art8(1).N1.E2", graph.OPTION)} == {
        f"Activity:{BACK}",
        f"Activity:{YES}",
    }
    assert any(e.source == "Art11(2)" and e.target == "Art11(1).N1" for e in g.edges_of_type(graph.MAY_LIMIT))
    assert len(g.out_edges("Art8(1).N1", "FORMALIZED_AS")) == 2


def test_the_comparison_says_where_the_drafts_differ():
    rows = {c["clause"]: c for c in review.compare(drafted())}
    assert rows["Art8(1)"]["kind"] and rows["Art8(1)"]["checkable"]
    assert rows["Art11(1)"]["checkable"]  # both say the log cannot settle it
    assert not rows["Art14(1)"]["kind"]  # not drafted here


def filled(form, correct=review.YES, approve=review.YES):
    return form | {
        "reviewer": "Người thử",
        "norms": {k: {"correct": correct, "note": ""} for k in form["norms"]},
        "readings": {k: {"approve": approve, "note": ""} for k in form["readings"]},
    }


def test_a_person_must_decide_everything():
    state = {"clauses": drafted()}
    form = review.blank(state, "sha")
    with pytest.raises(ValueError, match="reviewer"):
        review.approve(state, "sha", form)
    with pytest.raises(ValueError, match="correct"):
        review.approve(state, "sha", form | {"reviewer": "x"})
    with pytest.raises(ValueError, match="sai luật"):
        review.approve(state, "sha", filled(form, correct=review.NO))
    with pytest.raises(ValueError, match="bản nháp khác"):
        review.approve(state, "other", filled(form))
    assert len(review.approve(state, "sha", filled(form))["readings"]) == 2
    assert review.approve(state, "sha", filled(form, review.NO, review.NO))["readings"] == []


def test_every_reading_passes_its_counterexamples():
    assert [
        f for g in review.every_reading(drafted()).values() for r in g for f in readings.failures(r)
    ] == []


def test_the_command_line_from_draft_to_check(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(review, "RESULTS", tmp_path)
    with pytest.raises(SystemExit, match="confirm-external"):
        cli.main(["draft"])
    with pytest.raises(SystemExit, match="Chưa"):
        cli.main(["check"])
    sha = review.text_sha(source.POLICY)
    cli._write(cli.DRAFT, {"version": "t", "model": "tay", "source": sha, "clauses": drafted()})
    cli.main(["show"])
    text = (tmp_path / "REVIEW.md").read_text(encoding="utf-8")
    assert "Không kiểm được từ log" in text and "Chưa quy tắc nào có hiệu lực" in text
    with pytest.raises(SystemExit):
        cli.main(["approve"])
    form = json.loads((tmp_path / cli.FORM).read_text(encoding="utf-8"))
    cli._write(cli.FORM, filled(form))
    cli.main(["show"])  # keeps the filled form
    cli.main(["approve"])
    capsys.readouterr()
    cli.main(["check"])
    assert "2 cách hiểu được duyệt" in capsys.readouterr().out
    signed = json.loads((tmp_path / cli.APPROVED).read_text(encoding="utf-8"))
    cli._write(cli.APPROVED, signed | {"readings": [*signed["readings"], "x"]})
    with pytest.raises(SystemExit, match="Duyệt lại"):  # edited by hand
        cli.main(["check"])
    cli._write(cli.APPROVED, signed)
    for form_now in (filled(form, review.NO, review.NO), form, form | {"norms": {"a": "có"}}, {}):
        cli._write(cli.FORM, form_now)  # approval withdrawn, or the form is broken
        with pytest.raises(SystemExit, match="Duyệt lại"):
            cli.main(["check"])
    with pytest.raises(SystemExit, match="Phiếu"):
        cli.main(["approve"])
    cli._write(cli.FORM, filled(form))
    monkeypatch.setattr(review, "code_digest", lambda: "changed")
    with pytest.raises(SystemExit, match="Duyệt lại"):
        cli.main(["check"])


def test_the_draft_command_stops_on_a_service_error_and_continues_from_saved_replies(tmp_path, monkeypatch):
    from v90.base import llm
    from v90.base.llm import ServiceError

    replies = [{"norms": [NORMS["Art8(1)"]]}, LINK8, None, {"norms": [NORMS["Art11(1)"]]}, LINK11]

    def http(body):
        reply = replies.pop(0)
        if reply is None:
            raise ServiceError("Network error.")
        return {"content": reply, "input": 1, "output": 1, "ms": 1}

    monkeypatch.setattr(review, "RESULTS", tmp_path)
    monkeypatch.setattr(source, "CLAUSES", ("Art8(1)", "Art11(1)"))
    monkeypatch.setattr(llm, "_http", http)
    monkeypatch.setattr(llm, "SPACING", 0)
    with pytest.raises(SystemExit, match="Art11"):
        cli.main(["draft", "--confirm-external"])
    assert not (tmp_path / cli.DRAFT).exists()
    cli.main(["draft", "--confirm-external"])  # Art8(1) comes from the cache
    assert replies == []
    assert {p.name for p in tmp_path.iterdir()} == {"cache", cli.DRAFT, cli.FORM, "REVIEW.md", "graph.json"}


def test_the_reviewer_sees_the_condition_beside_every_count():
    asked = "if the parties agree to change the total amount of credit after the conclusion of the credit agreement"
    norm = NORMS["Art8(1)"] | {
        "quote": source.clause("Art8(2)").text[3:-1],
        "earlier": ["assesses the consumer's creditworthiness"],
        "later": "any significant increase in the total amount of credit",
        "condition": asked,
    }
    acts = [event("Art8(2).N1.E1", option("W_Validate application")), event("Art8(2).N1.E2", option(YES))]
    state = {
        "model": "tay",
        "clauses": {"Art8(2)": extract.draft(Model({"norms": [norm]}, {"events": acts}), "Art8(2)")},
    }
    rows = [
        {"concept:name": YES, "lifecycle:transition": "complete", "time:timestamp": "2016-01-01T00:00:00Z"}
    ]
    text = review.markdown(state, [rows])
    assert readings.BROKEN + readings.IF_APPLIES in text
    assert f'Nếu "{asked}"' in text


def test_the_reviewer_is_told_when_the_law_does_not_name_the_bearer():
    text = review.markdown({"model": "tay", "clauses": drafted()}, [])
    assert "Câu trích không nêu ai phải làm" in text.split("### Art11(1).N1")[1]
    assert "Câu trích không nêu ai phải làm" not in text.split("### Art11(1).N1")[0]


def test_a_draft_saved_before_a_check_existed_is_checked_again():
    old = drafted()
    norm = old["Art11(1)"]["norms"]["Art11(1).N1"] | {"condition": ""}
    old["Art11(1)"]["norms"]["Art11(1).N1"] = norm
    assert norm["problems"] == []
    new = extract.rechecked(old)
    assert new["Art11(1)"]["norms"]["Art11(1).N1"]["problems"]
    assert new["Art8(1)"] == old["Art8(1)"]
