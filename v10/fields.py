"""Who may use, hear about and read each field of a record.

The policy of v9.0 says which events a person sees. This table goes further down: for a role and a purpose
it grants a field one right at a time.

use         the field may feed a check made for this person
conclusion  the person may hear what such a check says
value       the person may read the field itself

A field without a grant is masked before anything is checked. So two cases that differ only there give
the same words, the same order, the same counts and the same log. `conclusion` without `use`, or the other
way round, masks too: either way the person may not hear a result that rests on the field. The relation
to the case is part of the purpose, as v9.0 decides it: `handle` needs somebody who worked on the case,
`audit` somebody who did not. An unapproved or edited table grants nothing. No table at all (None) is how
v10.1 worked, kept as a control; the command line never runs that way.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import NamedTuple

from v90.base import rights
from v90.core.graph import ACT, CASE, LIFE, TIME, key

from .lawcheck import Check

USE, CONCLUSION, VALUE = RIGHTS = "use", "conclusion", "value"
PURPOSES = (rights.HANDLE, rights.AUDIT)
ALWAYS = frozenset((TIME, "EventID", "OfferID"))  # order, doubles and the right offer rest on these
VALUES = {
    "R13": "case:ApplicationType",
    "R14": "OfferedAmount",
    "R17": "CreditScore",
    "R18": "NumberOfTerms",
    "R19": "Selected",
    "R20": "case:RequestedAmount",
    "R21": "MonthlyCost",
}
KNOWN = ALWAYS | frozenset(VALUES.values())
KNOWN |= {
    CASE,
    rights.RESOURCE,
    "FirstWithdrawalAmount",
    "case:LoanGoal",
    "Accepted",
    "Action",
    "EventOrigin",
}
OPEN = frozenset((ACT, LIFE, "source", "version"))  # what the policy on events already decides
ADMIN = "người quản trị quyền"
NOT_USED = "Phần cần xem nằm ngoài quyền của bạn."
NOT_TOLD = "Kết quả của phép kiểm này không thuộc quyền nhận của bạn."


class Grants(NamedTuple):
    rows: frozenset[tuple[str, str, str, str]]  # (role, purpose, field, right)
    approved: str = ""


def digest(grants: Grants) -> str:
    return key(sorted(map(list, grants.rows)))


def approve(grants: Grants) -> Grants:
    """The administrator's act, bound to this exact table."""
    return grants._replace(approved=digest(grants))


def dump(grants: Grants) -> dict:
    return {"rows": sorted(map(list, grants.rows)), "approved": grants.approved}


def load(data: Mapping) -> Grants:
    if set(data) != {"rows", "approved"} or not isinstance(data["rows"], list):
        raise ValueError("Bảng quyền theo trường cần đúng hai mục rows và approved")
    for r in data["rows"]:
        if not (isinstance(r, list) and len(r) == 4 and all(isinstance(x, str) for x in r)):
            raise ValueError(f"{r}: mỗi dòng gồm vai trò, mục đích, trường, quyền")
        if r[1] not in PURPOSES or r[2] not in KNOWN or r[3] not in RIGHTS:
            raise ValueError(f"{r}: mục đích, trường hoặc quyền không có trong danh sách")
    return Grants(frozenset(map(tuple, data["rows"])), str(data["approved"]))


def propose(policy: rights.Policy) -> Grants:
    """A start to edit, not a grant: use and conclusion of what the checks read, for the roles that see
    the events. No value is ever proposed. What people did in the log suggests a role and gives no right."""
    who = [*((r, rights.HANDLE) for r in policy.roles), (rights.AUDITOR, rights.AUDIT)]
    read = ALWAYS | set(VALUES.values())
    return Grants(frozenset((*w, f, k) for w in who for f in read for k in (USE, CONCLUSION)))


def held(grants: Grants, access: rights.Access, right: str) -> frozenset[str]:
    """The fields on which this person has this right for this purpose."""
    if grants.approved != digest(grants):
        return frozenset()
    mine = (access.role, access.purpose)
    return frozenset(f for r, p, f, k in grants.rows if (r, p) == mine and k == right)


def kept(grants: Grants, access: rights.Access) -> frozenset[str]:
    return held(grants, access, USE) & held(grants, access, CONCLUSION)


def view(rows: Iterable[Mapping], access: rights.Access, grants: Grants | None) -> list[dict]:
    """The person's records with every field left out that must not reach a check made for them."""
    if grants is None:
        return list(rows)
    names = OPEN | kept(grants, access)
    return [{k: v for k, v in r.items() if k in names} for r in rows]


def needed(code: str, checks: Sequence[Check]) -> frozenset[str]:
    """The fields the answer on this check may rest on."""
    own = {c.rule.field for c in checks if c.name == code} | {VALUES.get(code, "")}
    return ALWAYS | (own - {""})


def masked(grants: Grants | None, access: rights.Access, needs: frozenset[str]) -> str | None:
    """Why this person gets no answer on a check with these needs. It never depends on the case."""
    if grants is None or needs <= kept(grants, access):
        return None
    return NOT_USED if needs - held(grants, access, USE) else NOT_TOLD


def able(grants: Grants, roles: Sequence[str], needs: frozenset[str]) -> str:
    """The first role that may hear the answer, then the auditor, or else whoever keeps the rights."""
    for role, purpose in (*((r, rights.HANDLE) for r in roles), (rights.AUDITOR, rights.AUDIT)):
        if needs <= kept(grants, rights.Access("", role, purpose, None)):
            return role
    return ADMIN
