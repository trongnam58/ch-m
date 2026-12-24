"""Independent acceptance cases for the existing system, intentionally outside discovery.

Run explicitly with pytest from the repository root. No LLM or BPIC data.
These describe missing capabilities as well as bugs. See the dated report.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from lawkg import source, verify
from v10 import find, rules, study
from v10 import references as ref


@pytest.mark.parametrize("unit", ["Art2(5)", "Art2(6)"])
def test_point_list_is_not_the_whole_paragraph(unit):
    assert any(
        x.source == unit and x.kind == ref.IN_PART for x in ref.limits("Art10(2)")
    )


def test_inside_scope_list_other_sentences_still_have_prerequisites():
    # The first sentence depends on 2(5) and 2(6) independently of the last sentence.
    assert {"Art2(5)", "Art2(6)"} <= set(ref.needs("Art6(3)"))


def test_materialized_kg_includes_real_citations_from_6_1():
    kg = study.build({}, {}, {})
    cited = {
        e.target for e in kg.edges if e.source == "Art6(1)" and e.type == "REFERS_TO"
    }
    assert {"Art2(3)", "Art2(5)", "Art2(6)"} <= cited


def test_absent_identifier_must_not_be_silently_promoted():
    assert ref.node("Art8(99)") is None


def test_future_version_locator_keeps_letter():
    # Transfer case only. This locator is not present in the project's original edition.
    targets = [
        c.target for c in ref.citations("Art5(1)", "Article 2(2a) of this Directive")
    ]
    assert targets == ["Art2(2a)"]


def test_quote_verifier_uses_exact_context_that_the_model_saw():
    # The test client supplies words found only at the end of the clause.
    unit = "Art5(1)"
    quote = ref.flat(ref.texts()[unit])[-69:]
    seen = []

    def respond(body):
        if body["response_format"]["json_schema"]["name"] == "terms":
            return {"content": {"terms": ["credit"]}}
        seen.append(json.loads(body["messages"][1]["content"])["provisions"][unit])
        return {"content": {"picks": [{"unit": unit, "role": "main", "quote": quote}]}}

    found = find.choose(SimpleNamespace(ask=respond), "pre-contractual information")
    assert seen
    assert not found or any(quote in text for text in seen)


@pytest.mark.parametrize(
    "change", [{"bearer": "credit intermediary"}, {"earlier": ["relevant database"]}]
)
def test_semantically_wrong_draft_is_flagged_before_unqualified_use(change):
    text = ref.texts()["Art8(1)"]
    quote = text[
        text.index("Member States") : text.index("database.") + len("database.")
    ]
    norm = {
        "quote": quote,
        "meaning": "test",
        "bearer": "creditor",
        "modality": "obligation",
        "kind": "order",
        "earlier": ["assesses the consumer's creditworthiness"],
        "later": "the conclusion of the credit agreement",
        "condition": "",
        "limit": "",
    }
    assert not verify.problems(norm, text)
    assert verify.problems(norm | change, text)


# The following is deliberately made up. It is not an obligation of the Directive.
FEE = "The creditor shall not collect a fee before the agreement is signed."
BAN = {
    "quote": FEE,
    "meaning": "test only",
    "bearer": "creditor",
    "modality": "prohibition",
    "kind": "order",
    "earlier": ["collect a fee"],
    "later": "the agreement is signed",
    "limit": "",
    "condition": "",
}


def test_no_unhandled_exception_if_linker_and_compiler_support_differ(monkeypatch):
    monkeypatch.setattr(source, "clause", lambda k: source.Clause(k, FEE, {}, {}))
    client = SimpleNamespace(ask=lambda body: {"content": {"norms": [BAN]}})
    result = study.draft(client, ["Art99"])
    assert "Art99" in result


def test_prohibition_never_becomes_a_positive_requirement():
    # Symbolic polarity check with synthetic activities. Bypass the draft stage
    # to isolate the compiler. An explicit refusal would also be safe.
    name = "Art99.N1"
    links = {
        f"{name}.E{i}": {"options": [{"activities": [a], "gap": ""}], "missing": ""}
        for i, a in enumerate(("O_Sent (online only)", "O_Accepted"), 1)
    }
    made = rules.compile_norm(name, BAN | {"problems": []}, links)
    rows = rules.trace(
        [
            rules._made("A", 500),
            ("O_Sent (online only)", 0, "A"),
            ("O_Accepted", 1, "A"),
        ]
    )
    assert all(rules.verdict(rule, rows) != rules.YES for rule in made)


def test_article_14_3_repayment_is_an_obligation_not_a_right_window():
    # Capability gap. No assertion that repayment is observable in BPIC.
    text = ref.texts()["Art14(3)"]
    quote = text[: text.index("withdrawal. The interest") + len("withdrawal.")]
    norm = {
        "quote": quote,
        "meaning": "test",
        "bearer": "consumer",
        "modality": "obligation",
        "kind": "window",
        "earlier": [
            "the despatch by him to the creditor of notification of the withdrawal"
        ],
        "later": "pay to the creditor",
        "limit": "no later than 30 calendar days",
        "condition": quote[3 : quote.index(",")],
    }
    assert not verify.problems(norm, text)
