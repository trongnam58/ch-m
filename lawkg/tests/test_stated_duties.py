"""Orders and periods stated through "Member States shall require that ...", and with the time between the
subject and its verb. All sentences are made up."""

import pytest

from lawkg import capability, propose

PARTIES = ("creditor", "credit intermediary", "consumer", "Member State", "unstated")
STATED = "Member States shall require that "


def found(sentence):
    (norm,) = propose.norms("x", sentence, PARTIES)
    keys = ("bearer", "kind", "modality", "earlier", "later", "limit", "problems")
    return {k: norm[k] for k in keys}


def order(earlier, later, modality="obligation"):
    return {
        "bearer": "creditor", "kind": "order", "modality": modality,
        "earlier": [earlier], "later": later, "limit": "", "problems": [],
    }  # fmt: skip


@pytest.mark.parametrize(
    ("sentence", "act"),
    [
        (STATED + "the creditor informs the consumer before the signature of the contract.",
         "informs the consumer"),
        (STATED + "before the signature of the contract, the creditor informs the consumer.",
         "informs the consumer"),
        (STATED + "the creditor, before the signature of the contract, informs the consumer.",
         "informs the consumer"),
        ("The creditor shall, before the signature of the contract, inform the consumer.",
         "inform the consumer"),
    ],
)  # fmt: skip
def test_an_order_without_shall_before_its_verb(sentence, act):
    assert found(sentence) == order(act, "the signature of the contract")


def test_a_period_in_a_required_clause():
    norm = found(STATED + "the creditor repays the sum within 14 days of the notification of withdrawal.")
    assert (norm["kind"], norm["bearer"], norm["limit"], norm["problems"]) == (
        "window",
        "creditor",
        "14 days",
        [],
    )
    assert norm["earlier"] == ["the notification of withdrawal"] and norm["later"] == "repays the sum"


def test_a_required_ban_on_doing_something_early_stays_a_ban():
    norm = found(STATED + "the creditor shall not charge a fee before the signature of the contract.")
    assert norm == order("charge a fee", "the signature of the contract", "prohibition")
    assert capability.operator(norm | {"condition": "", "quote": ""}) == capability.NOT_UNTIL


@pytest.mark.parametrize(
    "sentence",
    [
        "The creditor informs the consumer before the signature of the contract and shall keep a copy.",
        "Member States shall require that no creditor charges a fee before the signature of the contract.",
        "Member States shall prohibit the creditor from charging a fee before the signature of the contract.",
        STATED + "the creditor may charge a fee before the signature of the contract.",
        STATED + "the creditor does not charge a fee before the signature of the contract.",
        STATED + "the creditor, before the signature of the contract, consumers may inspect.",
    ],
)
def test_no_order_is_made_where_the_words_do_not_carry_one(sentence):
    assert found(sentence)["kind"] == "content"
