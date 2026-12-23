"""Run explicitly with pytest. Proposed acceptance tests for the current LawKG working tree.

Only the local policy, fake model replies and synthetic events are used.
The Vietnamese fragments below are the proposed public vocabulary for this patch.
"""

from collections import Counter
from copy import deepcopy
from hashlib import sha256

import pytest

from lawkg import graph, readings as r, review, source
from lawkg.tests.test_join import drafted as art5
from lawkg.tests.test_pipeline import drafted as art8_and_11

POLICY_SHA = "9b7d73ea6d8bd7ac04905bcef6b2cec1e5fec18f9d9f361582dd703a82d82ec5"
SENT, ONLINE, YES = "O_Sent (mail and online)", "O_Sent (online only)", "O_Accepted"
GAP = "chưa rõ nội dung"
BASE = r.Reading("C1", r.ORDER, ((SENT, ONLINE),), (YES,), None, (GAP,))
DONT_LINK = {("Art25(2)", "Art5"), ("Art25(2)", "Art8")}


def rows(offer="A", accepted="A", channel=SENT):
    trace = r._trace(
        [("O_Create Offer", 0, "A"), ("O_Create Offer", 1, "B"),
         (channel, 2, offer), (YES, 3, accepted)]
    )
    for i in (2, 3):
        trace[i]["EventID"] = f"evt-{i}"
    return trace


def pairs(edges, kind):
    return Counter((e["source"], e["target"]) for e in edges if e["type"] == kind)


def summary(group, trace):
    each, shared = review.tally(group, [trace])
    assert all(sum(each[g.id].values()) == 1 for g in group)
    assert sum(shared.values()) == 1
    return next(iter(shared)).casefold()


def test_source_view_drops_only_the_two_spurious_reverse_links():
    for clause in ("Art5(1)", "Art8(1)"):
        assert "Art25(2)" not in source.clause(clause).cited_by
    assert "Art7" in source.clause("Art5(1)").cited_by
    assert "Art11(2)" in source.clause("Art11(1)").cited_by


def test_graph_preserves_all_other_references_including_parents():
    before = pairs(source.policy()["policy"]["edges"], "REFERS_TO")
    assert sum(before.values()) == 189
    actual = pairs(graph.build({}).to_dict()["edges"], "REFERS_TO")
    assert actual == before - Counter(DONT_LINK)


def test_no_false_limit_survives_compilation():
    kg = graph.build(art5() | art8_and_11())
    limits = pairs(kg.to_dict()["edges"], "MAY_LIMIT")
    assert ("Art7", "Art5(1).N1") in limits
    assert ("Art11(2)", "Art11(1).N1") in limits
    assert not any(src == "Art25(2)" for src, _ in limits)


def test_policy_file_and_shared_cache_untouched():
    raw = deepcopy(source.policy())
    assert sum(pairs(raw["policy"]["edges"], "REFERS_TO").values()) == 189
    source.clause("Art5(1)")
    graph.build(art8_and_11())
    assert raw == source.policy()
    assert sha256(source.POLICY.read_bytes()).hexdigest() == POLICY_SHA


def test_order_can_be_observed_despite_a_gap():
    trace = rows()
    assert r.verdict(BASE, trace) == r.MET
    for text in [r.stated(BASE, trace).casefold(), summary([BASE], trace)]:
        assert "đúng thứ tự" in text and "thiếu bằng chứng" in text
        assert "vi phạm" not in text and "đạt" not in text


def test_wrong_offer_is_not_a_proven_legal_breach():
    trace = rows("B", "A")
    assert r.verdict(BASE, trace) == r.BROKEN
    text = summary([BASE], trace)
    assert "không thấy bước trước" in text and "vi phạm" not in text


@pytest.mark.parametrize("missing", [None, "", "  ", "null", "<NA>"])
def test_two_unknown_ids_do_not_make_a_match(missing):
    trace = rows(missing, missing)
    for text in [r.stated(BASE, trace).casefold(), summary([BASE], trace)]:
        assert "chưa xác định offer" in text
        assert all(term not in text for term in ("đạt", "đúng thứ tự", "vi phạm"))


def test_same_order_different_gaps_is_not_disagreement():
    other = BASE._replace(id="C2", gaps=("chưa rõ người nhận",))
    text = summary([BASE, other], rows())
    assert r.DEPENDS not in text
    assert "đúng thứ tự" in text and "thiếu bằng chứng" in text


def test_a_real_disagreement_survives_the_gap_warning():
    strict = BASE._replace(id="C2", earlier=((SENT,),))
    text = summary([BASE, strict], rows(channel=ONLINE))
    assert r.DEPENDS in text and "thiếu bằng chứng" in text


def test_unresolved_condition_and_gap_both_survive():
    conditional = BASE._replace(condition="if the parties agree")
    text = summary([conditional], rows())
    assert "nếu khoản này áp dụng" in text and "thiếu bằng chứng" in text


def test_an_unobserved_trigger_is_never_a_pass():
    text = summary([BASE], rows()[:-1])
    assert "không xảy ra" in text or "không thấy mốc sau" in text
    assert "đạt" not in text and "vi phạm" not in text


@pytest.mark.parametrize("sent, accepted", [(None, "A"), ("A", None)])
def test_missing_id_on_one_side_is_unresolved(sent, accepted):
    assert "chưa xác định offer" in summary([BASE], rows(sent, accepted))


def test_an_extra_missing_id_does_not_remove_valid_support():
    trace = rows()
    trace.insert(3, {**trace[2], "OfferID": None, "EventID": "extra"})
    assert r.verdict(BASE, trace) == r.MET


def test_deduplication_preserves_both_gaps():
    draft = art5()["Art5(1)"]
    key = "Art5(1).N1"
    link = draft["links"][key + ".E1"]
    first = link["options"][0]
    link["options"] = [{**first, "gap": GAP}, {**first, "gap": "người nhận"}]
    (reading,) = r.of(draft, key)
    assert set(reading.gaps) == {GAP, "người nhận"}


def test_report_and_cli_show_gaps_without_claiming_compliance(tmp_path, monkeypatch, capsys):
    import json

    from lawkg import __main__ as cli
    from lawkg.tests.test_pipeline import filled

    monkeypatch.setattr(review, "RESULTS", tmp_path)
    # Both supported triggers occur after the same validation.
    trace = r._trace([("O_Create Offer", 0, "A"), ("W_Validate application", 1, None),
                      ("O_Returned", 2, "A"), (YES, 3, "A")])
    for i, row in enumerate(trace[1:], 1):
        row["EventID"] = f"event-{i}"
    monkeypatch.setattr(cli, "_logs", lambda: [trace])
    cli._write(cli.DRAFT, {"version": "t", "model": "fake", "source": review.text_sha(source.POLICY),
                           "clauses": art8_and_11()})
    cli.main(["show"])
    report = (tmp_path / "REVIEW.md").read_text(encoding="utf-8")
    form = json.loads((tmp_path / cli.FORM).read_text(encoding="utf-8"))
    cli._write(cli.FORM, filled(form))
    cli.main(["approve"])
    capsys.readouterr()
    cli.main(["check"])
    for output in (report, capsys.readouterr().out):
        assert "đúng thứ tự, thiếu bằng chứng" in output
        assert "không rõ có xét tín dụng" in output
    assert "1999/468/EC" in report
