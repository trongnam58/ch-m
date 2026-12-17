"""Deterministic differential tests across extra owners, copies, missing fields and sources."""

from itertools import product
from random import Random

import pytest

from src.loan_v3 import d4
from src.loan_v35 import evidence, study


@pytest.mark.parametrize("seed,n,count", [(935, 3, 6000), (452, 4, 12000)])
def test_independent_reference_on_sampled_records(seed, n, count):
    rng = Random(seed)
    options = [
        dict(
            d4.record(d4.CREATE, f"2016-01-01T00:0{minute}:00Z", eid, owner, score),
            lifecycle=life,
            source=src,
        )
        for minute, eid, owner, score, src, life in product(
            (1, 2),
            ("x", "y", "b", "c", "a", None),
            ("x", "y", None),
            ("0", "700", "701", None),
            ("A", "B"),
            ("complete", ""),
        )
    ]
    observed = set()
    for i in range(count):
        anchor = dict(
            d4.record(
                d4.ACCEPT,
                "2016-01-01T00:03:00Z",
                None if n == 4 and i % 11 == 0 else "a",
                None if n == 4 and i % 7 == 0 else "x",
            ),
            source="A",
            lifecycle="complete" if i % 3 else "",
        )
        rows = [*rng.choices(options, k=n), anchor]
        (kg,) = evidence.assess(rows)
        sql = evidence.relational(rows)
        _, gaps, conflicts, valid, _, _ = study._facts(
            list(map(evidence.normalize, rows)), n
        )
        expected = (
            "CONFLICT"
            if conflicts
            else "INSUFFICIENT"
            if gaps or not valid
            else next(iter(valid.values())).upper()
        )
        observed.add(expected)
        assert kg["status"] == sql["status"] == expected, (seed, i, rows, kg, sql)
    assert observed == {"CONFLICT", "INSUFFICIENT", "POSITIVE", "ZERO"}
