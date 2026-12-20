"""Graph-constrained citation and a separately checked evidence claim for each case."""
from v69_live import ROOT, SOURCE, MODEL

RUN = ROOT / "results/loan/v70/run01"
OLD = ROOT / "results/loan/v69_live/run01/report"
SPEC = RUN / "protocol.json"
PACKETS = RUN / "requests.jsonl"
JOURNAL = RUN / "journal.jsonl"
REPORT = RUN / "report"
