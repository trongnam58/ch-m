"""Independent interval semantics for a finite projection.

Each condition has a lower and upper truth bound. Conjunction and disjunction
take the componentwise min and max. A tie, missing fact or unresolved join
can widen a bound; it can never create a positive witness.
"""
from collections import defaultdict
from dataclasses import dataclass
from enum import IntEnum
from math import isfinite
from numbers import Real

import pandas as pd

from v5.graph import ACT, CASE, TIME, LIFE, CREATE, ACCEPT, PENDING

POS, NEG, GAP, SKIP = "ENTAILED", "CONTRADICTED", "BASELESS", "NO_OUTPUT"
TARGETS = (POS, NEG, GAP)


class Truth(IntEnum):
    FALSE = 0
    OPEN = 1
    TRUE = 2

    def invert(self):
        return Truth(2-self.value)


NO, MAYBE, YES = Truth


def known(value):
    return YES if value else NO


@dataclass(frozen=True)
class Finding:
    label: str
    reason: str
    # Private offsets are for local diagnostics only. They confer no read authority.
    offsets: tuple = ()


def finding(value,reason,refs=()):
    return Finding({NO:NEG,MAYBE:GAP,YES:POS}[value],reason,tuple(sorted(set(refs))))


def stamp(x):
    if x is None or isinstance(x,(bool,int,float)):
        return None
    try:
        t = pd.Timestamp(x)
        if t.tz is not None and not pd.isna(t):
            return int(t.value)
    except (ValueError,TypeError,OverflowError):
        pass
    return None


def guard(row,condition):
    if not condition:
        return YES
    field,op,expected = condition
    v = row.get(field)
    if v is None:
        return MAYBE
    if op=="==" and isinstance(expected,(bool,str)):
        return known(v==expected) if type(v) is type(expected) else MAYBE
    if not isinstance(v,Real) or isinstance(v,bool) or not isfinite(v):
        return MAYBE
    if op==">":
        return known(v>expected)
    if op=="==":
        return known(v==expected)
    raise ValueError("Unsupported numeric operator")


class Projection:
    """Timestamp DAG with no edge between equally timed observations."""
    def __init__(self,rows):
        if not rows or not rows[0].get(CASE) or any(
                r.get(CASE)!=rows[0][CASE] or not r.get(ACT) for r in rows):
            raise ValueError("Expected a single nonempty case")
        self.rows = rows
        self.times = [stamp(r.get(TIME)) for r in rows]
        self.by = defaultdict(list)
        for j,r in enumerate(rows):
            self.by[r[ACT]].append(j)

    def before(self,i,j,days=None,adjacent=False):
        if i==j:
            return NO
        x,y = self.times[i],self.times[j]
        if x is None or y is None or x==y:
            return MAYBE
        if x>y or (days is not None and y-x>days*86_400_000_000_000):
            return NO
        if adjacent:
            if any(t is not None and x<t<y for t in self.times):
                return NO
            if any(k not in (i,j) and t in (None,x,y) for k,t in enumerate(self.times)):
                return MAYBE
        return YES

    def completed(self,i):
        phase = self.rows[i].get(LIFE)
        if not isinstance(phase,str) or not phase.strip():
            return MAYBE
        return known(phase.casefold()=="complete")

    def owner(self,i):
        row = self.rows[i]
        code = row.get("OfferID")
        if row[ACT]==CREATE:
            code = row.get("EventID") or code
        return code if isinstance(code,str) and code.strip() else None

    def possible_origins(self,i):
        if self.rows[i][ACT]==CREATE:
            return {i}
        owner = self.owner(i)
        return {j for j in self.by[CREATE] if self.before(j,i)!=NO
                and (not owner or not self.owner(j) or owner==self.owner(j))}

    def linked(self,i,j):
        # Even a unique candidate is not an observed identifier. The bounds allow
        # a source that was omitted by the projection.
        a,b = self.owner(i),self.owner(j)
        if a and b:
            return known(a==b)
        left,right = self.possible_origins(i),self.possible_origins(j)
        if left and right and left.isdisjoint(right):
            return NO
        return MAYBE

    def pending_guard(self,anchor,rule):
        """Bound a guarded claim on the accepted offer over all compatible origins.

        This is a stability check conditional on the observed creation inventory.
        It does not certify that the inventory, link or lifecycle is complete.
        """
        accept = [a for a in self.by[ACCEPT] if self.before(a,anchor)!=NO]
        if not accept:
            return MAYBE
        values = set()
        for a in accept:
            possible = self.possible_origins(a)
            if not possible or self.before(a,anchor)==MAYBE:
                values.add(MAYBE)
            for o in possible:
                values.add(min(self.before(o,a),guard(self.rows[o],rule.guard)))
        return next(iter(values)) if len(values)==1 else MAYBE

    def edge(self,rule,i,j,robust):
        relation = self.before(i,j,rule.days,rule.template.startswith("Chain "))
        if robust and rule.a.startswith("O_") and rule.b.startswith("O_"):
            relation = min(relation,self.linked(i,j))
        if robust:
            for z in (i,j):
                if self.rows[z][ACT].startswith("W_"):
                    relation = min(relation,self.completed(z))
        return relation

    def evaluate(self,rule,robust=False):
        src = self.by[rule.a]
        tpl = rule.template
        if tpl=="Existence":
            if not src:
                return finding(NO,"absent_activity")
            checks = [(guard(self.rows[i],rule.guard),i) for i in src]
            # The local v6.5 cost check requires every recorded creation.
            universal = robust and rule.a==CREATE and rule.guard and rule.guard[0]=="MonthlyCost"
            result = (min if universal else max)(v for v,_ in checks)
            refs = [i for v,i in checks if v==result]
            return finding(result,"all_creations" if universal else "exists",
                           src if universal or result!=YES else refs[:1])
        dst = self.by[rule.b]
        if tpl=="Not Co-Existence":
            return finding(known(not (src and dst)),"mutual_exclusion",src[:1]+dst[:1])
        if tpl not in ("Response","Chain Response","Precedence","Chain Precedence",
                       "Not Response","Not Precedence"):
            return Finding(SKIP,"unknown_relation")
        reverse = tpl.endswith("Precedence")
        forbid = tpl.startswith("Not ")
        anchors,others = (dst,src) if reverse else (src,dst)
        if not anchors:
            # A predecessor's guard is observable on the left even if no
            # right-side obligation was triggered. No rows to inspect, or
            # an unreadable predicate, is different from known inapplicability.
            if rule.guard and (not src or any(guard(self.rows[i],rule.guard)==MAYBE for i in src)):
                return finding(MAYBE,"missing_guarded_trigger")
            return finding(YES,"no_trigger_on_trace")
        values,refs = [],[]
        any_guard = False
        for a in anchors:
            enabled = YES if reverse else guard(self.rows[a],rule.guard)
            if enabled==NO:
                continue
            any_guard = True
            refs.append(a)
            candidates = []
            for o in others:
                i,j = (o,a) if reverse else (a,o)
                edge = self.edge(rule,i,j,robust)
                # For a prerequisite carrying a guard the property belongs to
                # the predecessor. For a response it controls the trigger.
                check = min(edge,guard(self.rows[i],rule.guard)) if reverse else edge
                candidates.append((check,o))
            strength = max((v for v,_ in candidates),default=NO)
            if strength!=NO:
                refs.append(next(i for v,i in candidates if v==strength))
            if robust and reverse and rule.a==CREATE and rule.b==PENDING and rule.guard:
                strength = self.pending_guard(a,rule)
            if forbid:
                strength = strength.invert()
            values.append(max(enabled.invert(),strength))
        if not any_guard:
            # Every observed antecedent has a known, false guard. An unknown
            # value would have entered the loop and propagated both bounds.
            return finding(YES,"all_conditions_false",anchors)
        outcome = min(values)
        reason = {YES:"all_observed_triggers",NO:"counterexample_on_trace",
                  MAYBE:"unresolved_evidence"}[outcome]
        return finding(outcome,reason,refs)
