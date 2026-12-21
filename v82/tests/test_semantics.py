"""Hand-specified boundary cases for the BPIC v8.2 indicators."""

import math
import unittest
from datetime import UTC, datetime, timedelta

from v82.semantics import evaluate


def event(eid, activity, seconds=0, owner=None, life="complete", **fields):
    t = datetime(2023, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)
    return {
        "case:concept:name": "case",
        "EventID": eid,
        "concept:name": activity,
        "OfferID": owner,
        "time:timestamp": t.isoformat(),
        "lifecycle:transition": life,
        **fields,
    }


def offer(eid="o", seconds=1, cost=77, score=640, **fields):
    return event(
        eid, "O_Create Offer", seconds, MonthlyCost=cost, CreditScore=score, **fields
    )


def call(eid, seconds, life):
    return event(eid, "W_Call after offers", seconds, life=life)


def dispatch(seconds=2, owner="o", channel="mail and online"):
    return event("send", f"O_Sent ({channel})", seconds, owner)


APP = event("app", "A_Create Application")
VALIDATE = event("valid", "A_Validating", 6)
PENDING = event("pending", "A_Pending", 9)
ACCEPTED = event("accept", "O_Accepted", 8, "o")
CANCEL = event("cancel", "A_Cancelled", 14 * 86400 + 2)


class SemanticChecks(unittest.TestCase):
    check = staticmethod(evaluate)

    def test_empty_and_not_triggered(self):
        self.assertEqual({x["state"] for x in self.check([]).values()}, {"UNKNOWN"})
        self.assertEqual({x["state"] for x in self.check([APP]).values()}, {"INACTIVE"})

    def test_mixed_case_or_source_rejected(self):
        for field in ("case:concept:name", "source", "version"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check([APP, offer() | {field: "other"}])

    def test_lifecycle_is_not_contact(self):
        rows = [
            APP,
            offer(),
            dispatch(),
            call("s", 3, "schedule"),
            call("b", 4, "start"),
            call("x", 5, "ate_abort"),
            VALIDATE,
        ]
        result = self.check(rows)["R12"]
        self.assertEqual(result["state"], "VIOLATION")
        anchor = result["facets"]["anchors"][0]
        self.assertTrue(anchor["scheduled"] and anchor["started"] and anchor["aborted"])
        self.assertFalse(anchor["completed"])
        self.assertEqual(anchor["content"], "UNKNOWN")
        self.assertFalse(result["facets"]["independently_verified"])

    def test_multiple_validations_keep_their_own_precedence(self):
        later = event("again", "A_Validating", 8)
        rows = [
            APP,
            offer(),
            dispatch(channel="online only"),
            VALIDATE,
            call("c", 7, "complete"),
            later,
        ]
        result = self.check(rows)["R12"]
        first, second = result["facets"]["anchors"]
        self.assertEqual([first["state"], second["state"]], ["VIOLATION", "SATISFIED"])
        self.assertEqual(result["state"], "VIOLATION")
        self.assertNotIn("c", first["evidence"])
        self.assertEqual(second["evidence"], ["app", "o", "send", "c", "again"])
        self.assertEqual(second["content"], "UNKNOWN")

    def test_ties_never_broken_by_id(self):
        for t in (2, 6):
            rows = [APP, offer(), dispatch(), call("zz", t, "complete"), VALIDATE]
            self.assertEqual(self.check(rows)["R12"]["state"], "UNKNOWN")
            self.assertEqual(self.check(rows), self.check(rows[::-1]))

    def test_no_context_cannot_confirm_call(self):
        rows = [APP, offer(), call("c", 4, "complete"), VALIDATE]
        self.assertEqual(self.check(rows[1:])["R12"]["state"], "UNKNOWN")
        self.assertEqual(
            self.check(rows + [offer("other", 3)])["R12"]["state"], "UNKNOWN"
        )
        self.assertEqual(self.check(rows + [dispatch(5)])["R12"]["state"], "VIOLATION")
        self.assertEqual(self.check(rows + [dispatch(7)])["R12"]["state"], "SATISFIED")

    def test_conflicting_duplicate_even_if_one_is_complete(self):
        rows = [
            APP,
            offer(),
            call("same", 3, "complete"),
            call("same", 3, "suspend"),
            VALIDATE,
        ]
        result = self.check(rows)["R12"]
        self.assertEqual(result["state"], "CONFLICT")
        self.assertNotIn("same", result["evidence"])

    def test_dispatch_window_and_channel(self):
        rows = [offer(seconds=0), CANCEL]
        self.assertEqual(self.check(rows + [dispatch(2)])["R15"]["state"], "SATISFIED")
        self.assertEqual(self.check(rows + [dispatch(1)])["R15"]["state"], "VIOLATION")
        self.assertEqual(
            self.check(rows + [dispatch(channel="online only")])["R15"]["state"],
            "VIOLATION",
        )
        tied = dispatch(14 * 86400 + 2)
        self.assertEqual(self.check(rows + [tied])["R15"]["state"], "UNKNOWN")

    def test_dispatch_link_and_timestamps_required(self):
        self.assertEqual(self.check([dispatch(), CANCEL])["R15"]["state"], "UNKNOWN")
        self.assertEqual(
            self.check([offer(seconds=4), dispatch(), CANCEL])["R15"]["state"],
            "CONFLICT",
        )
        for bad in (None, math.nan, "2023-01-01T00:00:00"):
            result = self.check([CANCEL | {"time:timestamp": bad}])["R15"]
            self.assertEqual(result["state"], "UNKNOWN")

    def test_score_from_exact_accepted_offer(self):
        rows = [offer("zero", score=0), offer(), ACCEPTED, PENDING]
        result = self.check(rows)["R17"]
        self.assertEqual(result["state"], "SATISFIED")
        self.assertEqual(result["evidence"], ["o", "accept", "pending"])
        for value, expected in (
            (0, "UNKNOWN"),
            (-1, "CONFLICT"),
            (math.nan, "UNKNOWN"),
            (True, "UNKNOWN"),
            (float("inf"), "UNKNOWN"),
        ):
            with self.subTest(value=value):
                self.assertEqual(
                    self.check([offer(score=value), ACCEPTED, PENDING])["R17"]["state"],
                    expected,
                )

    def test_tied_multiple_and_revoked_acceptances(self):
        rows = [offer(), ACCEPTED, PENDING]
        self.assertEqual(
            self.check([*rows, event("accept2", "O_Accepted", 7, "o")])["R17"]["state"],
            "UNKNOWN",
        )
        self.assertEqual(
            self.check([*rows, event("refusal", "O_Refused", 4, "o")])["R17"]["state"],
            "CONFLICT",
        )
        tied = ACCEPTED | {"time:timestamp": PENDING["time:timestamp"]}
        self.assertEqual(
            self.check([offer(), tied, PENDING])["R17"]["state"], "UNKNOWN"
        )

    def test_cost_quantifiers_and_joint_conflict(self):
        result = self.check([offer(), offer("other", cost=0)])["R21"]
        self.assertEqual(result["state"], "VIOLATION")
        self.assertEqual(result["facets"]["existential_state"], "SATISFIED")
        self.assertEqual(result["evidence"], ["o", "other"])
        self.assertEqual(
            self.check([offer(cost=0, OfferedAmount=0)])["R21"]["state"], "CONFLICT"
        )
        self.assertEqual(self.check([offer(cost=math.nan)])["R21"]["state"], "UNKNOWN")

    def test_submicrosecond_time_and_utc_offsets(self):
        send = dispatch() | {"time:timestamp": "2023-01-01T01:00:02.000000001+01:00"}
        cancel = CANCEL | {"time:timestamp": "2023-01-01T00:00:02.000000002Z"}
        self.assertEqual(
            self.check([offer(), send, cancel])["R15"]["state"], "SATISFIED"
        )
