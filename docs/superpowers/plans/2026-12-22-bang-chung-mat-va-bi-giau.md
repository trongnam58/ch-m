# v8.9 Implementation Plan

> **For agentic workers:** executed natively in one session (superpowers:executing-plans). The owner asked for implementation right away, so there is no separate plan review.

**Goal:** one mechanism that gives correct, non-leaking and useful compliance answers when evidence is missing by error or hidden by access rights.

**Architecture:** the viewer's rights select a view of the case graph; the v8.8 assumption calculus judges that view with the hidden types declared; one calibrated probability model decides whether to conclude, lean or stay open; an optional LLM only parses questions and words the packet, and a symbolic checker reads every sentence.

**Tech Stack:** Python 3.11 in the project venv, numpy, scipy, sqlite3, pytest, httpx (live mode only). No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-22-bang-chung-mat-va-bi-giau-design.md`

## Global Constraints

- New code only in `v89/`, `Run-Study89.ps1`, `BPIC89.md`. `v88/*.py` stays byte-identical (digest `6ceff0fc…`).
- D4 is never read. No API call in this session; live mode needs an explicit confirmation.
- 21 rules are scored: the frozen reference leaves R06 undecided.
- Machine has little free memory: stream views, at most 2 workers by default.
- Commit only when the owner asks.

## Review Focus

- A person unknown to the policy, or an unapproved policy: refuse, never fall back to full access. (Task 1)
- An event type the policy has never seen: hidden. (Task 1)
- A view with no event left, or without `O_Create Offer`: an answer with its gaps named, no crash. (Task 2)
- An LLM reply that is empty, malformed or cites unknown facts: template text. (Task 4)
- Two logs that differ only in hidden events: identical bytes in the response. (Tasks 2 and 5)

## Tasks

### Task 1: rights and graph — `rights.py`, `kg.py`
- `propose(logs, roles=5, share=1/3) -> Policy`; `decide(policy, person, purpose, rows) -> Access | None`; `view(rows, access) -> list`
- `Knowledge(policy)`; `.retrieve(rows, access, early=True) -> Retrieval(events, touched_forbidden)`; `sql_view(rows, policy, access) -> list`
- Tests: unapproved, revoked, unknown person, own events, auditor who handled the case, unknown type hidden; graph = predicate = SQL on random cases; late filtering touches forbidden nodes, early checking none.

### Task 2: verdicts on a view — `judge.py`
- `restrict(model, visible) -> Model`; `judge(rows, model, access=None) -> Judgement(findings, fired, doubts)`; `signature(judgement, code) -> tuple`
- Tests: without access the supported verdicts equal the v8.8 tiers; hidden target never gives a supported violation; random logs and random hidden sets: supported verdict on the view = verdict on the log; hidden events never raise a doubt about the log.

### Task 3: noise and gate — `noise.py`, `gate.py`
- `corrupt(rows, rng) -> rows`; `fit(table, ...) -> Gate`; `Gate.probability(signature) -> float`; `Gate.level(finding, p, limited) -> str`
- Tests: input rows unchanged; same seed, same output; cut keeps the calibration risk under the budget on synthetic data; save and load give the same probabilities.

### Task 4: explanation and language — `explain.py`, `ask.py`, `llm.py`
- `packet(rows, access, policy, code, ...) -> dict`; `narrate(packet) -> list[dict]`; `check(sentences, packet) -> list[str]`; `mutations(sentences, packet)`; `parse(question) -> Request`; `write(packet, client) -> sentences | None`
- Tests: template passes its own check; every mutation is caught; no person, id or timestamp in the outbound body; malformed replies fall back.

### Task 5: session and access log — `service.py`
- `Session.ask(person, purpose, rows, question)`; `audit(ledger) -> dict`
- Tests: refusal is uniform; the ledger passes its own rules; three planted breaches are found.

### Task 6: evaluation, report, runner — `evaluate.py`, `protocol.py`, `report.py`, `output.py`, `__main__.py`, `Run-Study89.ps1`, `BPIC89.md`
- Dev run, external run (owner), live run (owner), verify.
- Tests: dev reference equals the frozen reference; v8.8 tiers reproduce 47.941 conclusions and 90 errors on F1–F9.
