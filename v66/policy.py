"""Resolve local controls and test the observability of otherwise unmapped clauses."""
from dataclasses import dataclass
import re

from v5.graph import Rule, catalog, CREATE, SENT
from .bounds import GAP, SKIP, Finding, Projection

# The two trace diagnostics already present in v5/probes.py are now typed queries.
# Their result depends on the data, including whether the guard is observable.
DIAGNOSTICS = {
    "R29":Rule("R29","Art5(6)","Response",SENT,"W_Call after offers",
               ("case:RequestedAmount",">",0)),
    "R30":Rule("R30","Art10(2)","Existence",CREATE,guard=("NumberOfTerms",">",0)),
}


@dataclass(frozen=True)
class Requirement:
    concept: str
    phrase: str
    fields: tuple
    activities: tuple


# Necessary facts for evaluating a clause directly when there is no approved
# technical proxy. A fact being present is never sufficient for a positive verdict.
REQUIREMENTS = (
    Requirement("withdrawal_window",r"period of withdrawal|withdraw from the credit agreement",
                ("WithdrawalDate","WithdrawalNotice","ContractConclusionTime"),
                ("A_Withdraw","Receive withdrawal notice","Contract concluded")),
    Requirement("early_repayment",r"early repayment|repaid early",
                ("EarlyRepaymentAmount","EarlyRepaymentDate","EarlyRepaymentCompensationFee"),
                ("Early repayment","A_Early repayment")),
    Requirement("overrun_notice",r"\boverrunning\b",
                ("OverrunStart","OverrunAmount","OverrunNoticeDate"),
                ("Overrun started","Overrun notified")),
    Requirement("database_consultation",r"consultation of a database|database consulted",
                ("DatabaseConsulted","DatabaseResult","ConsultationTime"),
                ("Consult database","Database consultation")),
    Requirement("credit_facility",r"overdraft facility",
                ("FacilityType","OverdraftLimit","RepaymentOnDemand"),
                ("Open overdraft","Register overdraft")),
    Requirement("repayment_schedule",r"amortisation table",
                ("AmortisationTable","RepaymentSchedule"),("Issue amortisation table",)),
    Requirement("surety",r"guarantee provided by|guarantor",
                ("Guarantor","GuaranteeType"),("Provide guarantee",)),
)


def scope(text,trace):
    if not isinstance(text,str) or not text.strip():
        return Finding(SKIP,"no_clause")
    normalized = " ".join(text.lower().split())
    for req in REQUIREMENTS:
        if not re.search(req.phrase,normalized):
            continue
        if not any(name in trace.by for name in req.activities) and not any(
                row.get(field) is not None for row in trace.rows for field in req.fields):
            return Finding(GAP,"missing_fact_"+req.concept)
    return Finding(SKIP,"no_local_definition")


def evaluate(trace,rule,*,text="",robust=False):
    """The executor never sees the requested code when there is no typed rule."""
    if rule is None:
        return scope(text,trace)
    return trace.evaluate(rule,robust=robust)


def classify(events,code,text=""):
    """Internal only. Return a projected label and its sensitivity to missing evidence."""
    trace = Projection(events)
    local = catalog().get(code)
    rule = local or DIAGNOSTICS.get(code)
    observed = evaluate(trace,rule,text=text)
    conservative = evaluate(trace,rule,text=text,robust=True)
    if conservative.label!=observed.label:
        conservative = Finding(GAP,"depends_on_unverified_fact")
    return observed,conservative
