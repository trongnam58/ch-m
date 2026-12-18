"""Trace-local review and experimental controls layered on the frozen v3.9."""

from pathlib import Path

from src.loan_v3 import common as c

HOME = Path(__file__).resolve().parent
PLAN = c.read(HOME / "protocol.json")
VERSION = PLAN["version"]
CODES = tuple(PLAN["codes"])
