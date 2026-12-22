"""Assumption ledger: append-only verdict records indexed by the atoms they need.

Beliefs map an atom to True (confirmed) or False (rejected); a missing atom stays
open. A belief change re-derives only the records that depend on a changed atom.
recompute() re-derives every record and must agree with update().
"""

from collections import Counter, defaultdict
from dataclasses import dataclass

CONFIRMED, OPEN, REJECTED = "CONFIRMED", "OPEN", "REJECTED"


@dataclass(frozen=True)
class Record:
    case: str
    rule: str
    verdict: str
    atoms: frozenset


def status(record, beliefs):
    values = [beliefs.get(a) for a in record.atoms]
    if any(v is False for v in values):
        return REJECTED
    if all(v is True for v in values):
        return CONFIRMED
    return OPEN


class Ledger:
    def __init__(self, records=()):
        self._records = []
        self._index = defaultdict(set)
        for r in records:
            self.append(r)

    def append(self, record):
        rid = len(self._records)
        self._records.append(record)
        for a in record.atoms:
            self._index[a].add(rid)
        return rid

    @property
    def records(self):
        return tuple(self._records)

    def dependents(self, atoms):
        return set().union(*(self._index.get(a, set()) for a in atoms))

    def recompute(self, beliefs):
        return tuple(status(r, beliefs) for r in self._records)

    def update(self, statuses, old, new):
        """(new statuses, touched record ids) after moving from old to new beliefs."""
        changed = {a for a in old.keys() | new.keys() if old.get(a) != new.get(a)}
        touched = self.dependents(changed)
        out = list(statuses)
        for rid in touched:
            out[rid] = status(self._records[rid], new)
        return tuple(out), touched

    def queue(self, beliefs, verdict=None):
        """Open atoms ranked by how many open records each would settle."""
        counts = Counter()
        for r in self._records:
            if verdict is not None and r.verdict != verdict:
                continue
            if status(r, beliefs) != OPEN:
                continue
            counts.update(a for a in r.atoms if a not in beliefs)
        # Ties by name: frozenset order changes with the interpreter's hash seed.
        return sorted(counts.items(), key=lambda item: (-item[1], item[0]))
