import pytest

from lawkg import source, verify

from .replies import NORMS


@pytest.mark.parametrize("name", NORMS)
def test_a_faithful_norm_passes(name):
    assert verify.problems(NORMS[name], source.clause(name).text) == []


def broken(name, **change):
    return " | ".join(verify.problems(NORMS[name] | change, source.clause(name).text))


def test_words_that_are_not_in_the_law_are_refused():
    assert "quote" in broken("Art8(1)", quote="the creditor shall score every customer")
    assert "earlier" in broken("Art8(1)", earlier=["the creditor scores the customer"])


def test_swapped_events_are_refused():
    n = NORMS["Art8(1)"]
    assert "direction" in broken("Art8(1)", earlier=[n["later"]], later=n["earlier"][0])


def test_a_dropped_or_changed_time_limit_is_refused():
    assert "limit" in broken("Art14(1)", limit="")
    assert "limit" in broken("Art14(1)", limit="30 calendar days")


def test_a_right_is_not_an_obligation():
    assert "modality" in broken("Art14(1)", modality="obligation")
    assert "modality" in broken("Art8(1)", modality="right")


def test_a_window_start_must_be_one_of_the_days_the_law_names():
    assert "direction" in broken("Art14(1)", earlier=["without giving any reason"])


def test_numbers_are_read_from_the_law_not_from_the_model():
    assert verify.durations("within 14 calendar days or three months") == [(14, "day"), (3, "month")]


def test_words_the_log_cannot_settle_are_listed():
    clause = source.clause("Art5(1)")
    assert "In good time" in verify.open_words(clause.text)


def test_citing_clauses_come_from_the_graph():
    assert "Art5(3)" in source.clause("Art5(1)").cited_by
    assert "Art11(2)" in source.clause("Art11(1)").cited_by


def test_a_sentence_with_a_duty_that_nobody_drafted_is_reported():
    text = source.clause("Art11(1)").text
    (left,) = verify.missed(text, [NORMS["Art11(1)"] | {"problems": []}])
    assert left.startswith("The information shall state the amount of the payments")
    assert len(verify.missed(text, [NORMS["Art11(1)"] | {"problems": ["refused"]}])) == 2


FULL8 = source.clause("Art8(2)").text[3:-1]


@pytest.mark.parametrize(
    "later",
    [
        "the parties agree to change the total amount of credit",
        "the creditor updates the financial information",
    ],
)
def test_only_an_event_after_the_word_before_can_be_the_later_one(later):
    norm = NORMS["Art8(1)"] | {
        "quote": FULL8,
        "earlier": ["the conclusion of the credit agreement"],
        "later": later,
    }
    assert "direction" in " ".join(verify.problems(norm, source.clause("Art8(2)").text))


@pytest.mark.parametrize("later", ["without giving any reason", "the conclusion of the credit agreement"])
def test_a_window_is_about_the_act_the_law_permits(later):
    assert "later" in broken("Art14(1)", later=later)


def test_a_window_keeps_every_starting_day_of_the_clause():
    n = NORMS["Art14(1)"]
    assert "earlier" in broken("Art14(1)", earlier=n["earlier"][:1])
    short = n["quote"].split(", or (b)")[0]
    assert "earlier" in broken("Art14(1)", quote=short, earlier=n["earlier"][:1])


def test_the_start_of_a_right_is_not_a_duty():
    quote = "That period of withdrawal shall begin (a) either from the day of the conclusion of the credit agreement"
    norm = {"quote": quote, "modality": "obligation", "kind": "order", "limit": "", "bearer": "consumer"}
    norm |= {
        "earlier": ["the conclusion of the credit agreement"],
        "later": "That period of withdrawal shall begin",
    }
    assert broken("Art14(1)", **norm)


def test_pieces_of_words_are_not_words_of_the_law():
    assert "earlier" in broken("Art8(1)", earlier=["sure"])
    assert "later" in broken("Art8(1)", later="the con")
