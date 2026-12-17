"""BPIC2017 evidence acquisition and verification, with v3.1 as frozen baseline."""

from src.loan_v3 import common

VERSION = "bpic2017-v3.2"
PROTOCOL = common.read(common.ROOT / "configs/loan_v32_protocol.json")
RANKING_K = PROTOCOL["ranking_k"]
READ_BUDGET = PROTOCOL["read_budget"]
