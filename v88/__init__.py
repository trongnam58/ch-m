"""BPIC 2017 v8.8: compliance checking with explicit assumptions.

Every verdict on the frozen 22-rule catalog carries the named facts it relies on.
PROVEN reuses the v8.7 decision, which needs only observation assumptions.
CONDITIONAL is the closed-world SQL verdict with its open assumptions, split by
whether each one met a passing test. REFUTED means a check or a mined invariant
contradicts one of them. Development data only: no network, no keys, no D4 access.
"""

VERSION = "8.8.0"
