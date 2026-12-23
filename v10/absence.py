"""Was the step never taken, or is its record missing? What the other events say about it.

Some events are written together. When one of them stands alone, its partner may be lost. When the
partner is there under another name, the step was probably not taken that way. The last answer is
the honest one: nothing on record speaks for either. On dev COVERED was right 92% of the time, but
only 43% of the steps called LOST had really been taken, so LOST says where to look first and
nothing more. v9.0 mines the dependencies; here
they are only read, and only from what the person may see.
"""

from collections.abc import Iterable, Mapping, Sequence

from v90 import repair
from v90.core.graph import ACT

LOST, COVERED, QUIET, UNKNOWN = "lost", "covered", "quiet", "unknown"
SAY = {
    LOST: "Có dấu vết thường đi kèm mà thiếu bước này. Có thể mất bản ghi, nên tìm ở đây trước.",
    COVERED: "Dấu vết đi kèm khớp với một bước khác, nên nhiều khả năng bước này không diễn ra.",
    QUIET: "Cả dấu vết thường đi kèm cũng không có. Có thể chưa làm, có thể mất cả cụm.",
    UNKNOWN: "Không có dấu vết nào nói được là chưa làm hay mất bản ghi.",
}


def _of(row: Mapping, offer: str | None) -> bool:
    return offer is None or not row[ACT].startswith("O_") or repair.offer(row) in (offer, None)


def explain(
    rows: Sequence[Mapping], step: Iterable[str], offer: str | None, known: repair.Dependencies
) -> str | None:
    """Why no activity of `step` is on record for this offer (None: for the case). None if one is."""
    step, mine = set(step), [r for r in rows if _of(r, offer)]
    if any(r[ACT] in step for r in mine):
        return None
    ties = [(a, {p.split("/")[0] for p in partners}) for a, partners, _ in known.same]
    ties = [(a, partners) for a, partners in ties if partners & step]
    if any({p.split("/")[0] for p in g.partners} & step for g in repair.gaps(mine, known.same)):
        return LOST
    names = {repair.event_name(r) for r in mine}
    if any(a in names for a, _ in ties):
        return COVERED
    return QUIET if ties else UNKNOWN
