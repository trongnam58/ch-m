import pytest

from research.rule_audit import audit
from v90.core.graph import catalog


def test_every_rule_is_read_against_the_clause_it_cites():
    rows = audit.load()
    assert list(rows) == list(catalog())
    assert audit.faults(rows) == []


def test_a_quote_that_is_not_in_the_cited_clause_is_refused():
    rows = audit.load()
    changed = rows | {"R07": rows["R07"] | {"quote": "the bank shall send every offer"}}
    assert audit.faults(changed) == ["R07: not in Art5(1)"]
    assert audit.faults(rows | {"R07": rows["R07"] | {"group": "?"}}) == ["R07: unknown group"]


def test_violations_are_counted_by_group():
    gold = {"a": {"R07": "VIOLATION", "R15": "VIOLATION"}, "b": {"R07": "SATISFIED", "R01": "INACTIVE"}}
    assert audit.violations(audit.load(), gold) == {"partial": (1, 2), "silent": (0, 0), "different": (1, 1)}


@pytest.mark.parametrize("part", ["groups", "table"])
def test_the_readme_shows_the_current_table(part):
    text = (audit.HOME / "README.md").read_text(encoding="utf-8")
    assert getattr(audit, part)(audit.load()) in text
