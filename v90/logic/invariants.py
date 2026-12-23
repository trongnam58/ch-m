"""Process invariants mined from clean development traces.

They serve two purposes only: refute an assumption when a view breaks one, and mark
an assumption as tested when a view passes a check that would catch one lost or
wrong event. An invariant needs full support on the training traces and a minimum
support. Callers cross-fit: a case is never assessed with invariants mined from its
own trace.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations

from ..core.graph import ACT, CREATE, LIFE, TIME, identifier
from ..core.sql import timestamp
from .assumptions import COMPLETE, LINKED, TIMED, UNIQUE, VALUED, atom, number

ANY = "*"  # pseudo-activity present in every trace; also "any application type"
FIELDS = (
    "OfferedAmount",
    "MonthlyCost",
    "NumberOfTerms",
    "FirstWithdrawalAmount",
    "CreditScore",
    "Selected",
)
POSITIVE_FIELDS = FIELDS[:5]
SUPPORT = 5
KINDS = (
    "cooc",
    "exclusive",
    "single",
    "order",
    "lifecycle",
    "terminal",
    "positive",
    "offer",
    "offer_single",
    "offer_exclusive",
    "offer_cover",
    "signs",
    "cover",
)


def _sign(value):
    x = number(value)
    if x is None:
        return "none"
    return "pos" if x > 0 else "zero" if x == 0 else "neg"


@dataclass(frozen=True)
class Profile:
    acts: frozenset
    counts: Counter
    first: dict
    last: dict  # activity -> lifecycle of its last event in view order
    incomplete: frozenset
    values: dict
    offers: dict  # offer id -> Counter of activities, offers with a visible creation
    signs: dict  # offer id -> {field: sign} of its creation
    orphans: Counter  # offer events whose creation is not in view
    kind: str | None  # application type


def profile(rows):
    counts = Counter(r[ACT] for r in rows)
    first, last, incomplete = {}, {}, set()
    values, offers, orphans = defaultdict(list), defaultdict(Counter), Counter()
    signs, kind = {}, None
    for r in rows:
        act = r[ACT]
        life = str(r.get(LIFE) or "").lower()
        t = timestamp(r.get(TIME))
        if t is not None and (act not in first or t < first[act]):
            first[act] = t
        last[act] = life
        if life != "complete":
            incomplete.add(act)
        if kind is None and isinstance(r.get("case:ApplicationType"), str):
            kind = r["case:ApplicationType"]
        if act == CREATE:
            for f in POSITIVE_FIELDS:
                values[act, f].append(number(r.get(f)))
        if act.startswith("O_"):
            owner = identifier(r.get("EventID") if act == CREATE else r.get("OfferID"))
            if owner is None:
                orphans[act] += 1
                continue
            offers[owner][act] += 1
            if act == CREATE:
                signs[owner] = {f: _sign(r.get(f)) for f in FIELDS}
    visible = {}
    for owner, c in offers.items():
        if c[CREATE]:
            visible[owner] = c
        else:
            orphans.update(c)
    return Profile(
        frozenset(counts),
        counts,
        first,
        last,
        frozenset(incomplete),
        dict(values),
        visible,
        {o: s for o, s in signs.items() if o in visible},
        orphans,
        kind,
    )


@dataclass(frozen=True)
class Model:
    vocabulary: frozenset
    cooc: frozenset  # (x, y): every trace with x has y; x may be ANY
    exclusive: frozenset  # (x, y): never in one trace
    single: frozenset  # x: at most once per trace
    order: frozenset  # (x, y): first x strictly before first y
    lifecycle: frozenset  # x: every x event is complete
    terminal: frozenset  # (x, lifecycles): the last x event ends in one of them
    positive: frozenset  # (activity, field): value > 0 on every event
    offer: frozenset  # (x, y): within one offer, x implies y
    offer_single: frozenset  # x: at most once per offer
    offer_exclusive: frozenset  # (x, y): never in one offer
    offer_cover: frozenset  # (x, (y1, y2)): every offer with x has y1 or y2
    signs: frozenset  # (field, x, has_x, application type, sign) per offer
    cover: frozenset  # (t, ys): every trace with t has one of ys

    def sizes(self):
        return {k: len(getattr(self, k)) for k in KINDS}


def _pairs(profiles):
    n, both, timed, before, incomplete, multi = (Counter() for _ in range(6))
    for p in profiles:
        for x in p.acts | {ANY}:
            n[x] += 1
            incomplete[x] += x in p.incomplete
            multi[x] += p.counts[x] > 1
            for y in p.acts:
                if x == y:
                    continue
                both[x, y] += 1
                if x in p.first and y in p.first:
                    timed[x, y] += 1
                    before[x, y] += p.first[x] < p.first[y]
    return n, both, timed, before, incomplete, multi


def _offer_level(profiles, support):
    seen, pair, multi = Counter(), Counter(), Counter()
    for p in profiles:
        for c in p.offers.values():
            for x in c:
                seen[x] += 1
                multi[x] += c[x] > 1
                for y in c:
                    if x != y:
                        pair[x, y] += 1
    offer = frozenset((x, y) for (x, y), k in pair.items() if k == seen[x] >= support)
    single = frozenset(x for x, k in seen.items() if k >= support and not multi[x])
    exclusive = frozenset(
        (x, y)
        for x in seen
        for y in seen
        if x < y and min(seen[x], seen[y]) >= support and not pair[x, y]
    )
    holders = [frozenset(c) for p in profiles for c in p.offers.values()]
    covers = set()
    for x in sorted(seen):
        group = [o for o in holders if x in o]
        if len(group) < support:
            continue
        options = [
            y
            for y in sorted(seen)
            if y != x and (x, y) not in offer and any(y in o for o in group)
        ]
        for pair_ in combinations(options, 2):
            if all(o.intersection(pair_) for o in group):
                covers.add((x, pair_))
    return offer, single, exclusive, frozenset(seen), frozenset(covers)


def _signs(profiles, acts, support):
    seen = defaultdict(Counter)
    for p in profiles:
        for owner, c in p.offers.items():
            for x in acts:
                for kind in (ANY, p.kind):
                    for f, s in p.signs[owner].items():
                        seen[f, x, bool(c[x]), kind][s] += 1
    return frozenset(
        (*cond, next(iter(c)))
        for cond, c in seen.items()
        if len(c) == 1 and sum(c.values()) >= support
    )


def _covers(profiles, vocab, cooc, support):
    out = set()
    for t in sorted(vocab | {ANY}):
        traces = [p.acts for p in profiles if t == ANY or t in p.acts]
        if len(traces) < support:
            continue
        options = sorted(
            y
            for y in vocab
            if y != t and (t, y) not in cooc and any(y in a for a in traces)
        )
        found = []
        for size in (2, 3) if t == ANY else (2,):
            for combo in combinations(options, size):
                chosen = set(combo)
                if any(set(f) <= chosen for f in found):
                    continue
                if all(a & chosen for a in traces):
                    found.append(combo)
        out |= {(t, combo) for combo in found}
    return frozenset(out)


def _terminal(profiles, n, support):
    ends = defaultdict(set)
    for p in profiles:
        for x, life in p.last.items():
            ends[x].add(life)
    return frozenset(
        (x, tuple(sorted(lives))) for x, lives in ends.items() if n[x] >= support
    )


def mine(profiles, support=SUPPORT):
    profiles = list(profiles)
    vocab = frozenset().union(*(p.acts for p in profiles))
    n, both, timed, before, incomplete, multi = _pairs(profiles)
    cooc = frozenset((x, y) for (x, y), k in both.items() if k == n[x] >= support)
    offer, offer_single, offer_exclusive, offer_acts, offer_cover = _offer_level(
        profiles, support
    )
    return Model(
        vocabulary=vocab,
        cooc=cooc,
        exclusive=frozenset(
            (x, y)
            for x in vocab
            for y in vocab
            if x < y and min(n[x], n[y]) >= support and not both[x, y]
        ),
        single=frozenset(x for x in vocab if n[x] >= support and not multi[x]),
        order=frozenset(
            (x, y) for (x, y), k in timed.items() if k >= support and before[x, y] == k
        ),
        lifecycle=frozenset(x for x in vocab if n[x] >= support and not incomplete[x]),
        terminal=_terminal(profiles, n, support),
        positive=_positive(profiles, support),
        offer=offer,
        offer_single=offer_single,
        offer_exclusive=offer_exclusive,
        offer_cover=offer_cover,
        signs=_signs(profiles, offer_acts, support),
        cover=_covers(profiles, vocab, cooc, support),
    )


def _positive(profiles, support):
    count, good = Counter(), Counter()
    for p in profiles:
        for name, vals in p.values.items():
            count[name] += len(vals)
            good[name] += sum(v is not None and v > 0 for v in vals)
    return frozenset(k for k, c in count.items() if c >= support and good[k] == c)


def _blame_order(model, p):
    """Atoms behind broken order invariants. One shared activity takes the blame."""
    broken = [
        (x, y)
        for x, y in model.order
        if x in p.first and y in p.first and p.first[y] < p.first[x]
    ]
    if not broken:
        return set(), broken
    if len(broken) > 1:
        late = set.intersection(*({x} for x, _ in broken))
        early = set.intersection(*({y} for _, y in broken))
        if late:
            # Its first event is late: a wrong time or a lost first event.
            a = next(iter(late))
            return {atom(TIMED, a), atom(COMPLETE, a)}, broken
        if early:
            # Deleting events never makes a first event earlier: a wrong time.
            return {atom(TIMED, next(iter(early)))}, broken
    out = set()
    for x, y in broken:
        out |= {atom(TIMED, x), atom(TIMED, y), atom(COMPLETE, x)}
    return out, broken


def _offer_checks(model, p, hit):
    for c in p.offers.values():
        for x, y in model.offer:
            if c[x] and not c[y]:
                hit("offer", {atom(COMPLETE, y), atom(LINKED, y)}, x, y)
        for x in model.offer_single:
            if c[x] > 1:
                hit("offer_single", {atom(LINKED, x), atom(UNIQUE, x)}, x)
        for x, y in model.offer_exclusive:
            if c[x] and c[y]:
                hit("offer_exclusive", {atom(LINKED, x), atom(LINKED, y)}, x, y)
        for x, ys in model.offer_cover:
            if c[x] and not any(c[y] for y in ys):
                atoms = {atom(COMPLETE, y) for y in ys} | {atom(LINKED, y) for y in ys}
                hit("offer_cover", atoms, x, ys)
    for owner, c in p.offers.items():
        observed = p.signs.get(owner, {})
        broken = defaultdict(set)
        for field, x, has, kind, sign in model.signs:
            if bool(c[x]) != has or kind not in (ANY, p.kind):
                continue
            if observed.get(field, sign) != sign:
                broken[field].add((x, has))
        for field, conditions in broken.items():
            atoms = {atom(VALUED, f"{CREATE}.{field}")}
            if (CREATE, True) not in conditions:
                # A value normal for offers in general but not for this offer's
                # events: the offer links are as suspect as the value.
                for x, has in conditions:
                    if x != CREATE:
                        atoms.add(atom(LINKED, x))
                        if not has:
                            atoms.add(atom(COMPLETE, x))
            hit("signs", atoms, field, len(conditions))


def assess(model, p):
    """(refuted atoms, tested atoms, fired invariants) for one view."""
    refuted, fired = set(), []

    def hit(name, atoms, *args):
        refuted.update(atoms)
        fired.append((name, *args))

    acts = p.acts | {ANY}
    for x, y in model.cooc:
        if x in acts and y not in p.acts:
            hit("cooc", {atom(COMPLETE, y)}, x, y)
    for x, y in model.exclusive:
        if x in p.acts and y in p.acts:
            hit("exclusive", {atom(UNIQUE, x), atom(UNIQUE, y)}, x, y)
    for x in model.single:
        if p.counts[x] > 1:
            hit("single", {atom(UNIQUE, x)}, x)
    blamed, broken = _blame_order(model, p)
    if broken:
        hit("order", blamed, len(broken))
    for x in model.lifecycle:
        if x in p.incomplete:
            hit("lifecycle", {atom(COMPLETE, x)}, x)
    for x, lives in model.terminal:
        if x in p.last and p.last[x] not in lives:
            hit("terminal", {atom(COMPLETE, x)}, x)
    for act, f in model.positive:
        if any(v is None or v <= 0 for v in p.values.get((act, f), ())):
            hit("positive", {atom(VALUED, f"{act}.{f}")}, act, f)
    _offer_checks(model, p, hit)
    for t, ys in model.cover:
        if t in acts and not p.acts.intersection(ys):
            hit("cover", {atom(COMPLETE, y) for y in ys}, t, ys)
    return frozenset(refuted), frozenset(tested(model, p) - refuted), fired


def _demands(model, p):
    acts = p.acts | {ANY}
    demand = defaultdict(set)
    for x, y in model.cooc:
        if x in acts:
            demand[y].add(x)
    for t, ys in model.cover:
        present = p.acts.intersection(ys) if t in acts else ()
        if len(present) == 1:
            demand[next(iter(present))].add(t)
    banned = set()
    for x, y in model.exclusive:
        if x in p.acts:
            banned.add(y)
        if y in p.acts:
            banned.add(x)
    return demand, banned


def _offer_guarded(model, p, y):
    """Would losing any one y event, in any visible offer, break an invariant?"""
    if p.orphans[y] or not p.offers:
        return False
    offers = list(p.offers.values())
    if y == CREATE:
        # A lost creation leaves its other offer events orphaned.
        return all(sum(c.values()) > c[CREATE] for c in offers)
    if sum(c[y] for c in offers) != p.counts[y]:
        return False
    implied = {w for w, z in model.offer if z == y}
    covers = [(w, ys) for w, ys in model.offer_cover if y in ys]
    rivals = {a if b == y else b for a, b in model.offer_exclusive if y in (a, b)}
    for c in offers:
        if not c[y]:
            # Absence is expected only next to an event the process excludes y with.
            if not any(c[r] for r in rivals):
                return False
            continue
        demanded = any(c[w] for w in implied) or any(
            c[w] and not any(c[z] for z in ys if z != y) for w, ys in covers
        )
        if c[y] != 1 or not demanded:
            return False
    return True


def tested(model, p):
    """Atoms a passing check would have refuted under one lost or wrong event."""
    out = set()
    demand, banned = _demands(model, p)
    for y in model.vocabulary | p.acts:
        if y not in p.acts:
            if y in banned:
                # The process excludes y here, so its absence is expected.
                out.add(atom(COMPLETE, y))
            continue
        out.add(atom(UNIQUE, y))
        if not p.orphans[y]:
            out.add(atom(LINKED, y))
        single = p.counts[y] == 1 and y in model.single and demand[y]
        if single or (y.startswith("O_") and _offer_guarded(model, p, y)):
            out.add(atom(COMPLETE, y))
    for x, y in model.order:
        if x in p.first and y in p.first and not p.first[y] < p.first[x]:
            out |= {atom(TIMED, x), atom(TIMED, y)}
    for act, f in model.positive:
        if p.values.get((act, f)):
            out.add(atom(VALUED, f"{act}.{f}"))
    # A sign flip of a field is caught when a sign invariant applies to every offer.
    fields = {f for f, *_ in model.signs}
    for field in fields:
        if p.offers and all(
            any(
                f == field and bool(c[x]) == has and kind in (ANY, p.kind)
                for f, x, has, kind, _ in model.signs
            )
            for c in p.offers.values()
        ):
            out.add(atom(VALUED, f"{CREATE}.{field}"))
    return out
