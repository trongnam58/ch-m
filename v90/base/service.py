"""Answer one person's question about one case, and keep an access log that checks itself.

Desk     judges what a person may see and builds the packets. It never returns anything
         computed from an event outside their view.
Session  decides access, answers, and records each step.
audit    treats the access log as an event log: the SQL templates that check loans check
         it, each request must follow one of two paths, every access decision is replayed
         under the policy of its time, and a hash chain shows edits.
"""

import json
import sqlite3
import time
import uuid
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from ..core.graph import ACT, CASE, DAY, LIFE, TIME, Rule, catalog, identifier, key
from ..core.sql import sql_record, statement, timestamp
from ..logic import invariants
from ..logic.assumptions import NO
from . import ask, explain, llm, rights
from .gate import Gate
from .judge import judge, observe
from .kg import READ, Knowledge

REFUSED = "Không có hồ sơ này hoặc không có quyền xem."
OFF_TOPIC = "Hệ thống chỉ trả lời về 22 kiểm tra, trong phần hồ sơ bạn được xem."
ASKED, ALLOWED, DENIED, FETCHED, CHECKED, ANSWERED, CLOSED = (
    "Q_Asked",
    "Q_Authorised",
    "Q_Denied",
    "Q_Retrieved",
    "Q_Checked",
    "Q_Answered",
    "Q_Closed",
)
# The only two complete requests.
PATHS = (
    (ASKED, DENIED, CLOSED),
    (ASKED, ALLOWED, FETCHED, CHECKED, ANSWERED, CLOSED),
)
PROBLEMS = ("chain", "paths", "controls", "decisions")
# Same templates as the loan rules. Precedence(a, b): every b has an earlier a.
CONTROLS = {
    "L1 access decided before retrieval": ("L1", Rule("L1", "", "Precedence", ALLOWED, FETCHED)),
    "L2 nothing retrieved after a refusal": ("R10", Rule("R10", "", "Not Co-Existence", DENIED, FETCHED)),
    "L3 text checked before the answer": ("L3", Rule("L3", "", "Precedence", CHECKED, ANSWERED)),
    "L4 every request closed within a day": ("L4", Rule("L4", "", "Response", ASKED, CLOSED, days=1)),
}


class Sight(NamedTuple):
    access: rights.Access
    withheld: frozenset
    findings: Mapping
    levels: Mapping  # rule -> (level, statement, probability)
    events: Mapping  # rule -> activity type -> days, visible events only
    references: Mapping


class Desk:
    def __init__(self, policy: rights.Policy, model: invariants.Model, release: Gate):
        self.policy, self.model, self.release = policy, model, release
        self.graph = Knowledge(policy)
        self.known = policy.vocabulary | model.vocabulary | READ
        self.names = sorted(self.known | policy.roles.keys())

    def look(self, rows: Sequence[Mapping], access: rights.Access) -> Sight:
        withheld = rights.hidden(access, self.known)
        view = rights.view(rows, access)
        findings = judge(observe(view, withheld), self.model)
        times = [t for r in view if (t := timestamp(r.get(TIME))) is not None]
        events, references = {}, {}
        for code in catalog():
            found = self.graph.retrieve(code, rows, access)
            days = defaultdict(list)
            for i in found.events:
                t = timestamp(rows[i].get(TIME))
                days[rows[i][ACT]].append(None if t is None else (t - min(times)) // DAY + 1)
            events[code], references[code] = dict(days), found.references
        levels = {k: self.release.level(f, bool(withheld)) for k, f in findings.items()}
        return Sight(access, withheld, findings, levels, events, references)

    def packet(self, sight: Sight, code: str) -> dict:
        f = sight.findings[code]
        able = self.graph.holders(explain.hidden_types(f, sight.withheld))
        return explain.packet(
            f, sight.levels[code], sight.events[code], sight.withheld, able, sight.references[code]
        )

    def overview(self, sight: Sight) -> dict:
        risk = {k: self.release.probability(f)[NO] for k, f in sight.findings.items()}
        return explain.overview(sight.levels, risk)


def _line(entry: Mapping) -> str:
    return json.dumps(entry, ensure_ascii=False, sort_keys=True)


class Ledger:
    """Append-only lines, each holding the hash of the one before.

    Whoever can rewrite the whole file can also drop or invent complete, lawful requests.
    Only the newest hash, noted somewhere else, shows that.
    shortcut: one process writes the file; use a database when several do.
    """

    def __init__(self, path: Path, clock: Callable[[], int] = time.time_ns):
        self.path, self.clock = path, clock
        lines = self.lines()
        self.last = lines[-1] if lines else {"hash": "", "time": 0}

    def lines(self) -> list[dict]:
        """Every entry, or ValueError when a line is not in the form `add` writes."""
        if not self.path.exists():
            return []
        out = []
        # Not splitlines: a name may hold a separator that JSON leaves as it is.
        for n, raw in enumerate(self.path.read_text(encoding="utf-8").split("\n"), 1):
            if raw:
                out.append(json.loads(raw))
                if _line(out[-1]) != raw:
                    raise ValueError(f"Access log line {n} was not written by this system")
        return out

    def add(self, request: str, event: str, person: str, purpose: str, case: str, **detail) -> None:
        body = {
            "request": request,
            "event": event,
            # Strictly later than the line before, so the order survives a coarse clock.
            "time": max(self.clock(), self.last["time"] + 1000),
            "person": str(person),
            "purpose": str(purpose),
            "case": str(case),
            "detail": detail,
            "prev": self.last["hash"],
        }
        self.last = {**body, "hash": key(body)}
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(_line(self.last) + "\n")


def _broken_chain(lines):
    """Positions of lines that were edited, moved or follow a missing line."""
    prev, out = {"hash": "", "time": 0}, []
    for i, x in enumerate(lines):
        whole = key({k: v for k, v in x.items() if k != "hash"}) == x["hash"]
        if not whole or x["prev"] != prev["hash"] or x["time"] <= prev["time"]:
            out.append(i)
        prev = x
    return out


def _states(rows, code, rule):
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE ev(act,t,id,owner,life,amount,score,terms,chosen,requested,cost,kind)")
        db.executemany("INSERT INTO ev VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", map(sql_record, rows))
        return {v for (v,) in db.execute(*statement(code, rule, False))}


def _replayed(entry, policies, cases) -> bool:
    """Would the policy named in this entry decide the same today?"""
    granted, detail = entry["event"] == ALLOWED, entry["detail"]
    policy = policies.get(detail.get("policy"))
    if policy is None:
        return not granted  # a policy nobody kept may have refused, never granted
    now = rights.decide(policy, entry["person"], entry["purpose"], cases.get(entry["case"], []))
    return granted == (now is not None) and detail.get("role") == (now.role if now else None)


def audit(lines: Sequence[Mapping], policies: Mapping[str, rights.Policy], cases: Mapping[str, list]) -> dict:
    """What is wrong with an access log, by kind (PROBLEMS). `policies`: version -> policy."""
    requests = defaultdict(list)
    for i, x in enumerate(lines):
        requests[x["request"]].append((i, x))
    out = {"chain": _broken_chain(lines), "paths": [], "controls": [], "decisions": []}
    for name, entries in requests.items():
        rows = [
            {
                ACT: x["event"],
                LIFE: "complete",
                "EventID": str(i),
                TIME: pd.Timestamp(x["time"], tz="UTC").isoformat(),
            }
            for i, x in entries
        ]
        out["controls"] += [
            (name, control) for control, (code, rule) in CONTROLS.items() if 0 in _states(rows, code, rule)
        ]
        askers = {(x["person"], x["purpose"], x["case"]) for _, x in entries}
        if tuple(x["event"] for _, x in entries) not in PATHS or len(askers) != 1:
            out["paths"].append(name)
        decisions = [x for _, x in entries if x["event"] in (ALLOWED, DENIED)]
        if not all(_replayed(x, policies, cases) for x in decisions):
            out["decisions"].append(name)
    return out


class Session:
    def __init__(
        self,
        desk: Desk,
        cases: Mapping[str, list],
        ledger: Ledger,
        client: llm.Client | None = None,
    ):
        self.desk, self.cases, self.ledger = desk, cases, ledger
        # The administrator, not the caller, decides whether text may leave.
        self.client = client if desk.policy.external else None

    def ask(self, person: str, purpose: str, case: str, question: str) -> dict:
        who = (uuid.uuid4().hex, person, purpose, case)

        def note(event, **detail):
            self.ledger.add(who[0], event, *who[1:], **detail)

        policy, rows = self.desk.policy, self.cases.get(case, [])
        note(ASKED)
        access = rights.decide(policy, person, purpose, rows)
        if access is None:
            note(DENIED, policy=rights.version(policy), role=None)
            note(CLOSED)
            return {"text": [REFUSED]}
        note(ALLOWED, policy=rights.version(policy), role=access.role)
        sight = self.desk.look(rows, access)
        note(FETCHED)
        answer = self._answer(sight, identifiers(rights.view(rows, access)), question)
        note(CHECKED, refused_wording=answer.pop("problems", []))
        note(ANSWERED, digest=key(answer))
        note(CLOSED)
        return answer

    def _answer(self, sight, secrets, question):
        """`secrets`: identifiers in the view. Hidden ones must not steer an answer either."""
        request = ask.read(question)
        if request.intent == ask.UNCLEAR and self.client:
            request = llm.parse(self.client, question, secrets)
        if request.intent == ask.NONE:
            return {"text": [OFF_TOPIC]}
        if request.intent == ask.UNCLEAR:
            options = "; ".join(f"{k} {explain.SHORT[k]}" for k in request.choices)
            return {"text": [f"Bạn hỏi kiểm tra nào? {options or 'Hãy nêu mã R01 đến R22.'}"]}
        whole = request.intent == ask.OVERVIEW
        packet = self.desk.overview(sight) if whole else self.desk.packet(sight, request.rule)
        sentences, problems = explain.narrate(packet, request.intent), []
        if self.client:
            sentences, problems = llm.word(self.client, packet, request.intent, secrets)
        problems += explain.check(sentences, packet, request.intent)
        return {
            "rule": request.rule,
            "intent": request.intent,
            "text": [s["text"] for s in sentences],
            "packet": packet,
            "problems": problems,
        }


def identifiers(rows: Sequence[Mapping]) -> set:
    """Every case, event, offer and person id of a case."""
    fields = (CASE, "EventID", "OfferID", rights.RESOURCE)
    return {v for r in rows for k in fields if (v := identifier(r.get(k)))}
