"""BPIC2017 version 3.7. All earlier source manifests remain independently verifiable."""

from pathlib import Path

from src.loan_v3 import common

HOME = Path(__file__).resolve().parent
PROTOCOL = common.read(HOME / "protocol.json")
VERSION = PROTOCOL["version"]
