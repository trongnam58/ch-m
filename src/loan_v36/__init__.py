"""Evidence-aware screening and paired D4 evaluation with a frozen v3.5 comparator."""

from src.loan_v3.common import ROOT, read

PROTOCOL = read(ROOT / "configs/loan_v36_protocol.json")
VERSION = PROTOCOL["version"]
