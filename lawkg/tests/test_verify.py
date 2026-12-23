import pytest

from lawkg import source, verify

from .replies import NORMS, ORDER8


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
        "condition": "if the parties agree to change the total amount of credit after the conclusion",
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


def test_a_condition_that_opens_the_sentence_may_not_be_lost():
    whole = NORMS["Art11(1)"]["quote"]
    assert "condition" in broken("Art11(1)", condition="")
    # The way the model lost it: the quote starts after the condition, so nothing in it looks wrong.
    assert "condition" in broken("Art11(1)", condition="", quote=whole.removeprefix("Where applicable, "))


def test_a_condition_behind_the_duty_of_the_member_states_may_not_be_lost():
    opening = "if the parties agree to change the total amount of credit after the conclusion of the credit agreement"
    norm = NORMS["Art8(1)"] | {
        "quote": FULL8,
        "earlier": ["assesses the consumer's creditworthiness"],
        "later": "any significant increase in the total amount of credit",
    }
    text = source.clause("Art8(2)").text
    assert "condition" in " ".join(verify.problems(norm, text))
    assert verify.problems(norm | {"condition": opening}, text) == []


def test_the_kind_of_agreement_a_duty_is_limited_to_may_not_be_lost():
    quote = source.clause("Art6(1)").text.split(". ")[1] + "."
    scope = "concerning a credit agreement as referred to in Article 2(3), (5) or (6)"
    norm = NORMS["Art8(1)"] | {
        "quote": quote,
        "earlier": ["provide the consumer with the information needed to compare different offers"],
        "later": "the consumer becomes bound by any credit agreement or offer",
        "limit": "In good time",
    }
    assert "condition" in " ".join(verify.problems(norm, source.clause("Art6(1)").text))
    assert verify.problems(norm | {"condition": scope}, source.clause("Art6(1)").text) == []


def test_other_limiting_words_are_listed_not_refused():
    quote = "Member States shall ensure that, " + ORDER8 + " on the basis of sufficient information, where "
    quote += "appropriate obtained from the consumer"
    norm = NORMS["Art8(1)"] | {"quote": quote}
    assert verify.problems(norm, source.clause("Art8(1)").text) == []
    assert verify.limits(quote, [""]) == ["where appropriate obtained from the consumer"]
    assert verify.limits(quote, ["where appropriate obtained from the consumer"]) == []


@pytest.mark.parametrize(
    "name, who", [("Art11(1)", "consumer"), ("Art8(1)", "consumer"), ("Art8(1)", "Member State")]
)
def test_the_one_who_receives_or_only_supervises_is_not_the_one_who_must_act(name, who):
    assert "bearer" in broken(name, bearer=who)


def test_a_bearer_the_quote_does_not_name_is_left_to_the_reviewer():
    assert broken("Art11(1)", bearer="creditor") == ""
    assert not verify.names("creditor", NORMS["Art11(1)"]["quote"])
    assert verify.names("creditor", NORMS["Art8(1)"]["quote"])


def test_a_party_inside_the_content_of_a_document_is_not_mistaken_for_the_subject():
    quote = "The information in question shall specify: (a) the type of credit; (b) the identity and the "
    quote += "geographical address of the creditor"
    norm = NORMS["Art8(1)"] | {"quote": quote, "kind": "content", "earlier": [], "later": ""}
    assert verify.problems(norm, source.clause("Art5(1)").text) == []
    sent = "The creditor shall inform the consumer."
    assert "bearer" in " ".join(verify.problems(norm | {"quote": sent, "bearer": "consumer"}, sent))


def test_a_sentence_that_only_says_what_counts_as_done_is_not_a_duty():
    quote = "The creditor shall be deemed to have fulfilled the information requirements in this paragraph"
    norm = NORMS["Art8(1)"] | {"quote": quote, "kind": "content", "earlier": [], "later": ""}
    text = source.clause("Art5(1)").text
    assert "modality" in " ".join(verify.problems(norm, text))
    assert verify.problems(norm | {"modality": "deeming"}, text) == []
    assert "modality" in broken("Art8(1)", modality="deeming")


def test_a_prohibition_is_not_an_obligation():
    text = "The creditor shall not charge a fee. The creditor shall inform the consumer."
    ban, duty = (s.strip() + "." for s in text.rstrip(".").split("."))
    norm = NORMS["Art8(1)"] | {"kind": "content", "earlier": [], "later": ""}
    assert "modality" in " ".join(verify.problems(norm | {"quote": ban}, text))
    assert verify.problems(norm | {"quote": ban, "modality": "prohibition"}, text) == []
    assert "modality" in " ".join(verify.problems(norm | {"quote": duty, "modality": "prohibition"}, text))


def test_only_the_first_verb_decides_whether_the_sentence_deems():
    quote = "The creditor shall keep a copy, which shall be deemed to be the original"
    assert verify.wrong_modality("obligation", quote) == []


def test_a_deadline_is_not_a_prohibition():
    assert verify.wrong_modality("obligation", "No later than 5 days the creditor shall repay") == []
    assert verify.wrong_modality("obligation", "No creditor shall charge a fee")


@pytest.mark.parametrize("number", ["", "3.10 ", "3.10. ", "(a) ", "2. (b) "])
def test_a_paragraph_number_does_not_hide_the_opening_condition(number):
    text = f"The file is kept. {number}In the event of suspicion, the creditor shall report."
    assert verify.lost_condition("the creditor shall report", [""], text) == ["In the event of suspicion"]
    assert verify.lost_condition("In the event of suspicion, the creditor shall report", [""], text)


@pytest.mark.parametrize(
    "words", ["This provision shall not apply", "The creditor shall not be obliged to lend"]
)
def test_an_exemption_is_not_a_prohibition(words):
    assert verify.wrong_modality("prohibition", words)
    assert verify.wrong_modality("obligation", words) == []


@pytest.mark.parametrize(
    "others", [["creditor or lender"], ["creditor or"], ["creditor or l", "creditor or lender"]]
)
def test_a_longer_name_at_the_same_place_does_not_win_over_the_bearer(others):
    quote = "Member States shall ensure that the creditor or lender assesses the consumer"
    for many in (others, [*others, *(f"creditor or lender {i}" for i in range(9)), "creditor or lender"]):
        assert verify.wrong_bearer("creditor", quote, many) is None
