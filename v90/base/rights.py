"""Who may see which events of a case. Fail closed.

The log says two things about a person: what they did overall and what they did in this
case. `propose` groups people by what they did and lists the activity types each group
performs. The proposal grants nothing until an administrator approves it, and an edit
after approval cancels the approval. A performer field shows past work, not a current
right, and BPIC 2017 records no department, rank or grant history, so none is made up.

A decision combines role (from behaviour), involvement in the case, purpose, and the
type and performer of each event. A refusal carries no reason.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage

from ..core.graph import ACT, identifier, key

RESOURCE = "org:resource"
SYSTEM = frozenset({"User_1"})  # performs every A_Submitted; an account, not a person
HANDLE, AUDIT = "handle", "audit"
AUDITOR = "auditor"


@dataclass(frozen=True)
class Policy:
    roles: Mapping[str, frozenset]  # role -> activity types its members may see
    people: Mapping[str, str]  # person -> role
    vocabulary: frozenset  # activity types the proposal knew
    auditors: frozenset = frozenset()  # named by the administrator, never mined
    revoked: frozenset = frozenset()
    external: bool = False  # may an outside language model receive filtered text?
    approved: str = ""  # digest of the approved content


@dataclass(frozen=True)
class Access:
    person: str
    role: str
    purpose: str
    activities: frozenset | None  # None: every type

    def sees(self, row: Mapping) -> bool:
        return self.activities is None or row[ACT] in self.activities or row.get(RESOURCE) == self.person


def dump(policy: Policy) -> dict:
    return {
        "roles": {r: sorted(a) for r, a in sorted(policy.roles.items())},
        "people": dict(sorted(policy.people.items())),
        "vocabulary": sorted(policy.vocabulary),
        "auditors": sorted(policy.auditors),
        "revoked": sorted(policy.revoked),
        "external": policy.external,
        "approved": policy.approved,
    }


def _names(value: object) -> frozenset:
    """A plain string would otherwise be read as a set of letters."""
    if not isinstance(value, list) or not all(isinstance(x, str) and x for x in value):
        raise ValueError("Expected a list of names")
    return frozenset(value)


def load(data: Mapping) -> Policy:
    if set(data) != set(dump(Policy({}, {}, frozenset()))) or type(data["external"]) is not bool:
        raise ValueError("Unexpected policy fields")
    roles, people = data["roles"], data["people"]
    if not (isinstance(roles, dict) and isinstance(people, dict)):
        raise ValueError("Roles and people must be objects")
    if not all(isinstance(r, str) for r in people.values()):
        raise ValueError("A person has one role")
    policy = Policy(
        roles={r: _names(a) for r, a in roles.items()},
        people=dict(people),
        vocabulary=_names(data["vocabulary"]),
        auditors=_names(data["auditors"]),
        revoked=_names(data["revoked"]),
        external=data["external"],
        approved=str(data["approved"]),
    )
    if not set(policy.people.values()) <= set(policy.roles) or AUDITOR in policy.roles:
        raise ValueError("A person has an undefined role")
    return policy


def digest(policy: Policy) -> str:
    return key({k: v for k, v in dump(policy).items() if k != "approved"})


def version(policy: Policy) -> str:
    """Names the policy a decision was made under, approval state included."""
    return key(dump(policy))


def approve(policy: Policy) -> Policy:
    """The administrator's act. The digest binds the approval to this exact content.

    shortcut: it proves the content is unchanged, not who approved it; sign the file
    when more than one person can write it.
    """
    return load({**dump(policy), "approved": digest(policy)})


def decide(policy: Policy, person: str, purpose: str, rows: Iterable[Mapping]) -> Access | None:
    """The viewer's access to one case, or None."""
    if policy.approved != digest(policy) or identifier(person) is None:
        return None
    if person in policy.revoked or person in SYSTEM:
        return None
    performers = [r.get(RESOURCE) for r in rows]
    if not performers:  # an unknown case, for auditors too
        return None
    involved = person in performers
    if purpose == AUDIT and person in policy.auditors and not involved:
        return Access(person, AUDITOR, purpose, None)
    if purpose == HANDLE and person in policy.people and involved:
        role = policy.people[person]
        return Access(person, role, purpose, policy.roles[role])
    return None


def view(rows: Iterable[Mapping], access: Access) -> list:
    return [r for r in rows if access.sees(r)]


def hidden(access: Access, vocabulary: Iterable[str]) -> frozenset:
    """Activity types the policy withholds. Never computed from the case itself."""
    return frozenset() if access.activities is None else frozenset(vocabulary) - access.activities


def propose(logs: Mapping, roles: int = 5, share: float = 1 / 3, minimum: int = 5) -> Policy:
    """Group people by the mix of activities they perform (Ward, square-root profiles).

    A role gets an activity type when at least `share` of its members performed it.
    People with fewer than `minimum` events join the nearest role.
    """
    did = defaultdict(Counter)
    for rows in logs.values():
        for r in rows:
            did[identifier(r.get(RESOURCE))][r[ACT]] += 1
    vocabulary = sorted({a for c in did.values() for a in c})
    people = sorted(p for p in did if p is not None and p not in SYSTEM)
    counts = np.array([[did[p][a] for a in vocabulary] for p in people], float)
    profile = np.sqrt(counts / counts.sum(1, keepdims=True))
    active = counts.sum(1) >= minimum
    label = np.zeros(len(people), int)
    label[active] = fcluster(linkage(profile[active], "ward"), roles, "maxclust")
    centre = {g: profile[label == g].mean(0) for g in np.unique(label[active])}
    for i in np.flatnonzero(~active):
        label[i] = min(centre, key=lambda g: float(((profile[i] - centre[g]) ** 2).sum()))
    order = sorted(centre, key=lambda g: (-int((label == g).sum()), int(g)))
    name = {g: f"VT{i}" for i, g in enumerate(order, 1)}
    return Policy(
        roles={
            name[g]: frozenset(
                a for a, s in zip(vocabulary, (counts[label == g] > 0).mean(0), strict=True) if s >= share
            )
            for g in order
        },
        people={p: name[g] for p, g in zip(people, label, strict=True)},
        vocabulary=frozenset(vocabulary),
    )
