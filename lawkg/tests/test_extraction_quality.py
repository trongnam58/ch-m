"""Adversarial and cost regressions. No provider or private pilot files needed."""

import json

import pytest

from lawkg import bench, capability, effects, extract, propose, source, verify

from .replies import NORMS
from .test_citations import UNITS, nodes, shape
from .test_pipeline import LINK8, Model


def test_switches_include_missed_and_spurious_targets():
    def cite(target, effect="except"):
        return {"target": target, "act": "this", "points": [], "effect": effect}

    a, b, c = map(cite, ("Art1", "Art2", "Art3"))
    report = bench.score({"s": [a, b]}, {"s": [a, c]})
    assert report["may switch the target off"] == bench.ratio(1, 2, 2)
    assert report["switch on matched targets"] == bench.ratio(1, 1, 1)
    extra = bench.score({"s": [a]}, {"s": [a, cite("Art1", "cites")]})
    assert extra["sentences with every target and effect right"] == 0
    assert bench.differences({"s": [a]}, {"s": [a, cite("Art1", "cites")]})


def test_unambiguous_reverse_is_repaired_without_a_second_completion():
    norm = NORMS["Art8(1)"]
    wrong = norm | {"earlier": [norm["later"]], "later": norm["earlier"][0]}
    client = Model({"norms": [wrong]}, LINK8)
    result = extract.draft(client, "Art8(1)")
    assert result["tries"] == 1 and not result["first_try"]
    assert result["repairs"][0]["field"] == "order"
    assert result["norms"]["Art8(1).N1"] == norm | {"problems": []}
    assert wrong["later"] != norm["later"] and len(client.bodies) == 2


def test_unique_missing_period_is_copied_exactly_and_the_right_stays_a_right():
    norm = NORMS["Art14(1)"]
    client = Model({"norms": [norm | {"limit": ""}]})
    found = extract.norms(client, source.clause("Art14(1)"))
    assert found["norms"] == [norm | {"problems": []}]
    assert not found["first_try"] and found["repairs"][0]["field"] == "limit"


def test_no_invented_quote_no_changed_deadline_no_multiple_or_negative_order_repaired():
    norm = NORMS["Art8(1)"]
    wrong = norm | {"earlier": [norm["later"]], "later": norm["earlier"][0]}
    for suffix in (
        " before the final decision",
        " unless it is waived",
        " and shall not approve",
        " and shall report",
    ):
        quote = norm["quote"] + suffix
        assert extract.local_repair(wrong | {"quote": quote}, quote, ("creditor",)) is None
    assert extract.local_repair(wrong, "no such passage", ("creditor",)) is None
    right = NORMS["Art14(1)"]
    assert extract.local_repair(right | {"limit": "10 days"}, right["quote"], ("consumer",)) is None


def test_longest_matching_words_must_be_complete_and_unambiguous(tmp_path):
    row = {"words": "credit", "options": [{"activities": ["A_Pending"], "gap": ""}]}
    assert propose.link({"e": "creditworthiness"}, [row])["e"]["options"] == []
    other = row | {
        "words": "CREDIT",
        "options": [{"activities": ["A_Accepted"], "gap": ""}],
    }
    for rows in ([row, other], [other, row]):
        result = propose.link({"e": "credit."}, rows)["e"]
        assert not result["options"] and "mâu thuẫn" in result["missing"]
    for bad in [
        row | {"options": [{"activities": ["A_Pending"]}]},
        row | {"options": [{"activities": ["A_Pending"], "gap": 123}]},
        row | {"options": [{"activities": ["A_Pending"], "gap": "", "field": "anything"}]},
        row | {"options": row["options"] * 2},
        row | {"options": [{"activities": ["A_Pending"] * 2, "gap": ""}]},
        row | {"options": [], "missing": ""},
        row | {"missing": 1},
        None,
    ]:
        path = tmp_path / "bad.json"
        path.write_text(json.dumps([bad]), encoding="utf8")
        with pytest.raises(ValueError):
            propose.table(path)


@pytest.mark.parametrize("duplicate", [True, False])
def test_duplicate_activity_or_equivalent_option_cannot_create_another_rule(duplicate):
    names = ["A_Pending", "O_Accepted"]
    options = [{"activities": names + names if duplicate else a, "gap": ""} for a in (names, names[::-1])]
    if duplicate:
        options = options[:1]
    bad = {"events": [{"event": "E", "options": options, "missing": ""}]}
    model = Model(*[bad] * extract.TRIES)
    assert extract.link(model, source.clause("Art8(1)"), {"E": "decide"}) is None


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        (
            "States shall not provide for the right of termination set out in Articles 2 and 4.",
            [effects.DISAPPLIES] * 2,
        ),
        (
            "A creditor is not entitled to the compensation referred to in Article 4.",
            [effects.DISAPPLIES],
        ),
        (
            "A creditor is entitled to the compensation referred to in Article 4.",
            [effects.RELIES],
        ),
        (
            "States shall not provide information on the right set out in Article 4.",
            [effects.RELIES],
        ),
        (
            "A copy is due except as provided for in Article 2(1) and in Article 4.",
            [effects.EXCEPT] * 2,
        ),
        (
            "A copy is due except as provided for in Article 2 and in accordance with Article 4.",
            [effects.EXCEPT, effects.RELIES],
        ),
    ],
)
def test_an_exclusion_has_a_local_scope(words, expected):
    links = effects.links(UNITS | {"Art3": words}, shape(nodes(), frozenset({"2099/1"})))
    assert [x.effect for x in links if x.source == "Art3"] == expected


@pytest.mark.parametrize(
    ("text", "action", "later"),
    [
        (
            "Member States shall ensure that the creditor is required to reassess creditworthiness before a loan is granted.",
            "reassess creditworthiness",
            "a loan is granted",
        ),
        (
            "Member States shall ensure that prior to modifying the terms, the creditor informs the consumer.",
            "informs the consumer",
            "modifying the terms",
        ),
        (
            "Prior to the signature of the contract, the creditor must inform the consumer.",
            "inform the consumer",
            "the signature of the contract",
        ),
    ],
)
def test_obligation_with_fronted_time_or_required_to(text, action, later):
    (n,) = propose.norms("test", text, verify.BEARERS)
    assert (n["kind"], n["earlier"], n["later"], n["bearer"]) == ("order", [action], later, "creditor")
    assert not n["problems"]


@pytest.mark.parametrize("prefix", ["is not required to", "may", "is required not to"])
def test_no_positive_duty_from_permission_or_negative(prefix):
    text = f"The creditor {prefix} pay before the conclusion of the agreement."
    assert all(capability.operator(n) is None for n in propose.norms("test", text, verify.BEARERS))


@pytest.mark.parametrize(
    "period",
    [
        "between one and seven days",
        "between 1 and 7 days",
        "from 1 to 7 days",
        "at least seven days",
        "no earlier than seven days",
    ],
)
def test_a_lower_bound_or_interval_is_not_an_upper_deadline(period):
    text = f"The creditor shall notify the consumer {period} after the conclusion of the agreement."
    (n,) = propose.norms("test", text, verify.BEARERS)
    assert capability.operator(n) is None
    assert n["limit"] == period
    # A model may drop the lower bound even if its quote is exact.
    bad = n | {
        "kind": "window",
        "earlier": ["the conclusion of the agreement"],
        "later": "notify the consumer",
        "limit": verify.DURATION.search(period)[0],
        "problems": [],
    }
    assert verify.problems(bad, text, verify.BEARERS)
    assert capability.operator(bad) is None


def test_required_to_simple_window_and_expiry_of_a_right():
    text = "The creditor is required to notify the consumer within seven days after the conclusion of the agreement."
    (n,) = propose.norms("test", text, verify.BEARERS)
    assert capability.operator(n) == capability.DUE_AFTER and n["later"] == "notify the consumer"
    expires = (
        "The withdrawal period shall expire 12 months and 14 days after the conclusion of the agreement."
    )
    (n,) = propose.norms("test", expires, verify.BEARERS)
    assert n["modality"] == "deeming" and capability.operator(n) is None
    assert n["limit"] == "12 months and 14 days"


def test_notify_is_an_action_and_not_a_negation():
    after = " before the signature of the contract."
    for negation, modality in [("", "obligation"), ("not ", "prohibition")]:
        (n,) = propose.norms(
            "test", "The creditor shall " + negation + "notify the consumer" + after, verify.BEARERS
        )
        assert n["modality"] == modality and n["earlier"] == ["notify the consumer"]
    assert not verify.BOUNDED.search("no more than seven days")


def test_passive_interval_preserves_two_possible_start_events_without_compiling():
    text = (
        "That notice shall be delivered to the consumer between one and five days after "
        "the signature of the contract or, where applicable, the submission of the application."
    )
    (n,) = propose.norms("test", text, verify.BEARERS)
    assert n["kind"] == "window" and n["limit"] == "between one and five days"
    assert "submission" in n["earlier"][0] and not capability.linkable(n)
