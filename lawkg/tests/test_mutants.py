"""Drafts made wrong on purpose, and the counts that say how well citations and norms are read."""

import pytest

from lawkg import bench, grounds, mutants, propose, verify

PARTIES = ("creditor", "consumer", "Member State", "unstated")
GOOD = "Before the conclusion of the credit agreement, the creditor shall provide the consumer with a copy"
TEXT = GOOD + ". The consumer may ask for a second copy."


def norm(**more):
    base = {
        "quote": GOOD, "bearer": "creditor", "modality": "obligation", "kind": "order", "limit": "",
        "earlier": ["provide the consumer with a copy"], "later": "the conclusion of the credit agreement",
        "condition": "", "meaning": "",
    }  # fmt: skip
    return base | more


@pytest.mark.parametrize(
    ("quote", "said"),
    [
        (GOOD, "obligation"),
        ("The creditor shall not charge a fee", "prohibition"),
        ("The consumer may withdraw", "right"),
        ("Member States shall ensure that the consumer may withdraw", "right"),
        ("Member States shall ensure that the creditor assesses the consumer", "obligation"),
        ("This applies to credit", None),
        ("Any information which the creditor may add shall be given apart", "obligation"),
        (
            "Member States shall ensure that, where the rate may change, the creditor shall not ask a fee",
            "prohibition",
        ),
        ("This Directive shall not apply to contracts for rent", "deeming"),
        ("The trader shall not be required to reimburse the costs", "right"),
        ("The consumer shall not be liable for the loss", "right"),
        ("The consumer shall be entitled to terminate the contract", "right"),
    ],
)
def test_the_first_verb_says_the_kind_of_norm(quote, said):
    assert grounds.main_modality(quote) == said


def test_a_right_draft_raises_neither_new_doubt():
    assert not any("chủ ngữ" in d or "Động từ" in d for d in grounds.doubts(norm(), TEXT, []))


def test_another_party_or_another_verb_is_put_to_the_reviewer():
    who = grounds.doubts(norm(bearer="consumer"), TEXT, [])
    verb = grounds.doubts(norm(modality="right"), TEXT, [])
    assert any("chủ ngữ" in d for d in who) and any("Động từ" in d for d in verb)


def test_no_change_of_a_plain_order_goes_through_in_silence():
    other = {"later": "the consumer pays"}
    said = {
        what: mutants.judged(norm(), norm() | change, TEXT, PARTIES)
        for what, change in mutants.changes(norm(), PARTIES, other)
    }
    assert {"events in the wrong order", "an event of another clause", "bearer left out"} <= said.keys()
    assert mutants.SILENT not in said.values()


def test_the_tally_counts_every_change_once():
    found = mutants.tally([("a", norm(), TEXT)], PARTIES)
    made = len(list(mutants.changes(norm(), PARTIES, {"later": ""})))
    assert found["norms"] == 1 and sum(sum(c.values()) for c in found["changes"].values()) == made


def cite(target, *points, effect="cites", act="this"):
    return {"act": act, "target": target, "points": list(points), "effect": effect}


def test_targets_points_and_effects_are_counted_apart():
    labels = {"s": [cite("Art1", "(a)", "(b)"), cite("Art2", effect="disapplies")], "t": []}
    found = {"s": [cite("Art1", "(a)"), cite("Art2")]}
    r = bench.score(labels, found)
    assert (r["units"]["right"], r["units"]["wanted"]) == (2, 2)
    assert (r["points"]["right"], r["points"]["given"], r["points"]["wanted"]) == (2, 2, 3)
    assert r["may switch the target off"]["recall"] == 0 and r["sentences with every target right"] == 1
    assert [d["id"] for d in bench.differences(labels, found)] == ["s"]


def test_nothing_to_count_gives_no_number():
    assert bench.ratio(0, 0, 0) == {
        "right": 0, "given": 0, "wanted": 0, "precision": None, "recall": None, "f1": None,
    }  # fmt: skip


def test_the_two_ways_to_number_an_act_are_one():
    a, b = {"s": [cite("Art1", act="2013/575")]}, {"s": [cite("Art1", act="575/2013")]}
    assert bench.score(a, b)["units"]["f1"] == 1


@pytest.mark.parametrize(
    ("sentence", "modality", "kind"),
    [
        ("This Directive shall apply to contracts concluded before 1 May.", "deeming", "content"),
        (
            "The rules shall not apply where the loan is repaid before the end of the period.",
            "deeming",
            "content",
        ),
        ("The creditor shall apply the agreed rate.", "obligation", "content"),
        ("The consumer shall not be liable for any cost.", "right", "content"),
        ("The creditor shall not charge the consumer.", "prohibition", "content"),
        ("Member States shall ensure that the consumer may withdraw at any time.", "right", "content"),
    ],
)
def test_scope_and_release_are_not_read_as_duties_or_bans(sentence, modality, kind):
    (made,) = propose.norms("Art1", sentence, PARTIES)
    assert (made["modality"], made["kind"], made["problems"]) == (modality, kind, [])


def test_a_model_that_calls_scope_a_duty_is_asked_about_it():
    text = "This Directive shall not apply to contracts for rent"
    wrong = norm(quote=text, bearer="unstated", kind="content", earlier=[], later="")
    assert any("Động từ" in d for d in grounds.doubts(wrong, text, []))


@pytest.mark.parametrize(
    ("sentence", "bearer", "modality"),
    [
        ("Member States shall require that the creditor act honestly.", "creditor", "obligation"),
        ("Member States shall also require the creditor to keep the records.", "creditor", "obligation"),
        ("Member States shall require that agreements are drawn up on paper.", "unstated", "obligation"),
        ("Member States shall prohibit advertising which misleads.", "unstated", "prohibition"),
        ("Member States shall ensure that the consumer may not waive the rights.", "consumer", "prohibition"),
        ("Member States shall require a licence.", "Member State", "obligation"),
        ("The creditor shall require the consumer to sign.", "creditor", "obligation"),
    ],
)
def test_what_a_state_must_bring_about_is_put_on_whoever_acts(sentence, bearer, modality):
    (made,) = propose.norms("Art1", sentence, PARTIES)
    assert (made["bearer"], made["modality"], made["problems"]) == (bearer, modality, [])


def test_a_state_named_in_place_of_the_creditor_is_refused():
    text = "Member States shall require that the creditor act honestly."
    wrong = norm(quote=text, bearer="Member State", kind="content", earlier=[], later="")
    assert any("bearer" in p for p in verify.problems(wrong, text, PARTIES))


def test_a_time_left_out_of_the_draft_is_put_to_the_reviewer():
    said = "The creditor shall reassess the consumer before any increase."
    plain = "The creditor shall keep the records."
    assert any("thứ tự" in d for d in grounds.doubts(norm(quote=said, kind="content"), said, []))
    assert not any("thứ tự" in d for d in grounds.doubts(norm(quote=plain, kind="content"), plain, []))
