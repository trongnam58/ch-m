"""What a drafted norm must be grounded in, which kinds are supported, and periods (K1, K2, K7, B4)."""

import pytest

from lawkg import capability, grounds, source, verify

FEE = "The creditor shall not collect a fee before the agreement is signed."
SHEET = "Before the agreement is signed, the creditor shall provide the consumer with the fee sheet."
PAY = "The creditor shall repay the deposit no later than 14 days after the withdrawal by the consumer."
MAY = "The consumer may withdraw from the agreement within 14 days of the conclusion of the agreement."


def norm(quote, earlier, later, modality="obligation", kind="order", bearer="creditor", **more):
    empty = {"meaning": "", "limit": "", "condition": ""}
    return empty | {
        "quote": quote, "earlier": list(earlier), "later": later, "modality": modality, "kind": kind, "bearer": bearer,
    } | more  # fmt: skip


BAN = norm(FEE, ["collect a fee"], "the agreement is signed", "prohibition")
DUTY = norm(SHEET, ["provide the consumer with the fee sheet"], "the agreement is signed")
DUE = norm(PAY, ["the withdrawal by the consumer"], "repay the deposit", kind="window", limit="14 days")
RIGHT = norm(
    MAY, ["the conclusion of the agreement"], "withdraw from the agreement", "right", "window", "consumer",
    limit="14 days",
)  # fmt: skip


@pytest.mark.parametrize(
    "good, operator",
    [
        (BAN, capability.NOT_UNTIL),
        (DUTY, capability.NEEDS_BEFORE),
        (DUE, capability.DUE_AFTER),
        (RIGHT, None),
    ],
)
def test_the_four_plain_shapes(good, operator):
    assert verify.problems(good, good["quote"]) == []
    assert capability.operator(good) == operator
    assert capability.linkable(good)


def test_a_right_with_a_period_never_becomes_a_duty():
    assert "quyền" in capability.refusal(RIGHT)
    assert capability.undescribed(RIGHT) is None


@pytest.mark.parametrize(
    "good, change",
    [
        (BAN, {"modality": "obligation"}),  # "shall not" read as "shall"
        (DUTY, {"modality": "prohibition"}),
        (DUTY, {"modality": "right"}),
        (RIGHT, {"modality": "obligation"}),
        (DUE, {"modality": "right"}),
        (DUTY, {"bearer": "consumer"}),
        (DUTY, {"bearer": "credit intermediary"}),
        (DUTY, {"earlier": ["fee sheet"]}),  # a thing, not an act
        (DUTY, {"earlier": ["sell the loan"]}),
        (DUTY, {"later": "the money is paid"}),
        (DUE, {"limit": "30 days"}),
        (DUE, {"limit": ""}),
        (DUE, {"earlier": ["repay the deposit"], "later": "the withdrawal by the consumer"}),
        (DUTY, {"earlier": ["the agreement is signed"], "later": "provide the consumer with the fee sheet"}),
    ],
)
def test_one_changed_field_is_refused(good, change):
    assert verify.problems(good | change, good["quote"])


def test_only_the_negation_separates_a_ban_from_a_duty():
    text = FEE.replace("shall not", "shall")
    turned = BAN | {"quote": text, "modality": "obligation"}
    assert verify.problems(turned, text) == []
    assert capability.operator(turned) == capability.NEEDS_BEFORE != capability.operator(BAN)
    assert verify.problems(turned | {"modality": "prohibition"}, text)


def test_every_supported_kind_has_a_reason_when_no_rule_is_made():
    for (kind, modality), support in capability.TABLE.items():
        assert support.operator or support.why, (kind, modality)
    odd = DUTY | {"modality": "deeming"}
    assert capability.refusal(odd) and not capability.linkable(odd)


@pytest.mark.parametrize(
    "change, why",
    [
        ({"bearer": "Member State"}, "cơ quan nhà nước"),
        ({"limit": "14 working days", "quote": PAY.replace("14 days", "14 working days")}, "ngày làm việc"),
        ({"earlier": ["the withdrawal by the consumer", "the notice"]}, "nhiều mốc"),
        ({"limit": "every 30 days"}, "lặp lại"),
        ({"limit": "30 days before", "quote": PAY.replace("after", "before")}, "tính lùi"),
    ],
)
def test_a_period_the_log_cannot_settle_is_refused_with_its_reason(change, why):
    assert why in capability.refusal(DUE | change)


def test_where_each_field_stands():
    places = grounds.places(DUTY, "1. " + SHEET)
    assert places["bearer"]["words"] == "creditor" and places["bearer"]["status"] == grounds.NAMED
    text = "1. " + SHEET
    for at in places.values():
        if at["start"] >= 0:
            assert text[at["start"] : at["end"]] == at["words"]


def test_a_passive_without_an_actor_is_open_and_not_refused():
    quote = "Before the agreement is signed, the consumer shall be informed of the rate."
    passive = norm(
        quote, ["the consumer shall be informed of the rate"], "the agreement is signed", bearer="unstated"
    )
    assert verify.problems(passive, quote) == []
    assert grounds.doubts(passive, quote, [])
    assert verify.problems(passive | {"bearer": "consumer"}, quote)


def test_a_duty_to_repay_is_not_the_right_to_withdraw():
    text = source.clause("Art14(3)").text
    assert "(b)" in text and "30 calendar days" in text
    first = source.clause("Art14(1)").text
    assert "14 calendar days" in first
