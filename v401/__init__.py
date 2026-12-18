"""BPIC2017, two explicitly scoped support policies."""

from pathlib import Path

from src.loan_v3 import common as c

HOME = Path(__file__).resolve().parent
PLAN = c.read(HOME / "protocol.json")
VERSION = PLAN["version"]
CODES = tuple(PLAN["primary"])
TRAPS = tuple(PLAN["traps"])
CONFIRM = frozenset(PLAN["confirmation_only"])
