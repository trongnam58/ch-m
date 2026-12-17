"""Versioned integration. Never patch or extend a predecessor's own inventory."""

from pathlib import Path

from src.loan_v3 import common

HOME = Path(__file__).resolve().parent
PLAN = common.read(HOME / "protocol.json")
VERSION = PLAN["version"]
CODES = tuple(PLAN["codes"])
