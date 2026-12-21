"""Private source checks on synthetic local cases, no external services."""

import unittest
from copy import deepcopy

from v80.core import Case
from v82.finance import assertion, check
from v82.tests.test_semantics import ACCEPTED, APP, PENDING, offer

REGISTRY = {
    "event_log": "loans",
    "mirror": "loans",
    "register": "accounting",
    "other": "settlement",
}
TIME = "2023-01-01T00:00:01Z"


def sample(*more, **changes):
    metadata = {"source": "event_log", "version": "r1", "currency": "EUR"} | changes
    rows = [
        APP | {"case:RequestedAmount": 1500},
        offer(OfferedAmount=1200),
        ACCEPTED,
        PENDING,
        *more,
    ]
    return Case([e | metadata for e in rows])


def fact(**changes):
    data = {
        "application": "case",
        "event": "o",
        "offer": "o",
        "field": "MonthlyCost",
        "as_of": TIME,
        "revision": "r1",
        "currency": "EUR",
        "source": "register",
        "value": 77,
        "allowed_sources": REGISTRY,
    }
    return assertion(**(data | changes))


def verify(case, code, *items):
    return check(case, code, assertions=items, allowed_sources=REGISTRY)


class FinanceChecks(unittest.TestCase):
    def test_corroborate_all_three_fields_without_mutating_decisions(self):
        case = sample()
        before = deepcopy(case.record)
        facts = [
            fact(field="OfferedAmount", value=1200),
            fact(
                offer="application",
                event="app",
                field="case:RequestedAmount",
                as_of="2023-01-01T01:00:00+01:00",
                value=1500,
            ),
            fact(),
        ]
        for code in ("R14", "R20", "R21"):
            self.assertEqual(verify(case, code, *facts), "corroborated")
        self.assertEqual(case.record, before)
        self.assertIsNone(case.record["legal_verdict"])

    def test_bpic_without_provenance_or_currency_stays_unverified(self):
        raw = Case([APP, offer(), ACCEPTED, PENDING])
        self.assertEqual(verify(raw, "R21", fact()), "unverified")
        self.assertEqual(verify(sample(currency=None), "R21", fact()), "unverified")
        self.assertEqual(verify(sample(Currency="USD"), "R21", fact()), "unverified")
        self.assertEqual(
            verify(sample(source="unregistered"), "R21", fact()), "unverified"
        )
        self.assertEqual(check(sample(), "R21", assertions=[fact()]), "unverified")
        self.assertEqual(check(sample(), "R21", allowed_sources=REGISTRY), "unverified")
        self.assertEqual(verify(sample(), "R12", fact()), "unverified")

    def test_exact_scope_required(self):
        for patch in (
            {"offer": "o2"},
            {"event": "o2"},
            {"event": "o2", "offer": "o2"},
            {"currency": "USD"},
            {"application": "case2"},
            {"field": "OfferedAmount"},
            {"revision": "r2"},
            {"as_of": "2023-01-01T00:00:01.000000001Z"},
            {"as_of": "2023-01-01T00:00:01"},
            {"source": "fake"},
            {"value": True},
            {"value": float("nan")},
            {"value": float("inf")},
        ):
            with self.subTest(patch=patch):
                self.assertEqual(verify(sample(), "R21", fact() | patch), "unverified")

    def test_family_from_registry_not_from_untrusted_row(self):
        case = sample(family="self_declared")
        self.assertEqual(verify(case, "R21", fact(source="mirror")), "unverified")
        self.assertEqual(verify(case, "R21", fact(source="event_log")), "unverified")
        self.assertEqual(
            verify(case, "R21", fact() | {"source": "mirror"}), "unverified"
        )
        with self.assertRaises(ValueError):
            fact(source="forged")
        with self.assertRaises(ValueError):
            fact(value=False)

    def test_conflict_veto_even_if_another_source_agrees(self):
        case = sample()
        self.assertEqual(
            verify(case, "R21", fact(), fact(source="other", value=0)), "conflict"
        )
        self.assertEqual(
            verify(case, "R14", fact(field="OfferedAmount", value=1199)), "conflict"
        )
        self.assertEqual(
            verify(case, "R21", fact(), fact(value=0, revision="expired")),
            "corroborated",
        )

    def test_every_monthly_cost_needs_an_independent_source(self):
        case = sample(offer("next", 11, cost=88))
        second = fact(
            offer="next", event="next", value=88, as_of="2023-01-01T00:00:11Z"
        )
        self.assertEqual(verify(case, "R21", fact()), "unverified")
        self.assertEqual(verify(case, "R21", fact(), second), "corroborated")
        self.assertEqual(verify(case, "R21", second | {"value": 99}), "conflict")
        case.record["details"]["R21"]["citations"].pop()
        self.assertEqual(verify(case, "R21", fact(), second), "unverified")

    def test_wrong_path_no_activation_and_stale_uid(self):
        case = sample()
        info = case.record["details"]
        info["R14"]["citations"] = info["R21"]["citations"]
        self.assertEqual(
            verify(case, "R14", fact(field="OfferedAmount", value=1200)), "unverified"
        )
        info["R21"]["citations"] = [["missing"]]
        self.assertEqual(verify(case, "R21", fact()), "unverified")
        self.assertEqual(verify(Case([APP]), "R21", fact()), "unverified")
