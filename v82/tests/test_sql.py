"""Parity on raw BPIC rows with two independent decision implementations."""

import random
import unittest
from unittest.mock import patch

from v82 import semantics, sql
from v82.tests import test_semantics as fixtures


class SQLChecks(fixtures.SemanticChecks):
    check = staticmethod(sql.evaluate)


class DifferentialChecks(unittest.TestCase):
    def test_sql_does_not_call_python_checker(self):
        with (
            patch.object(semantics, "evaluate", side_effect=AssertionError),
            patch.object(semantics, "_Application", side_effect=AssertionError),
        ):
            result = sql.evaluate([fixtures.offer()])
        self.assertEqual(result["R21"]["state"], "SATISFIED")

    def test_shuffled_missing_duplicate_and_tied_views(self):
        rng = random.Random(824)
        base = [
            fixtures.APP,
            fixtures.offer(),
            fixtures.dispatch(),
            fixtures.call("c", 4, "complete"),
            fixtures.VALIDATE,
            fixtures.ACCEPTED,
            fixtures.PENDING,
            fixtures.CANCEL,
        ]
        for _ in range(100):
            rows = [dict(e) for e in base if rng.random() > 0.12]
            if rng.random() < 0.5:
                rows.append(fixtures.offer("other", 3, cost=0))
            if rows and rng.random() < 0.5:
                rows.append(dict(rng.choice(rows)))
            for _ in range(3):
                if not rows:
                    break
                row = rng.choice(rows)
                field = rng.choice(
                    ["EventID", "lifecycle:transition", "OfferID", "time:timestamp"]
                )
                row[field] = rng.choice(
                    [None, fixtures.ACCEPTED[field], fixtures.PENDING[field]]
                )
            rng.shuffle(rows)
            self.assertEqual(semantics.evaluate(rows), sql.evaluate(rows[::-1]))
