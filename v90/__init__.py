"""BPIC 2017 v9.0: conclude more on damaged logs, and tell a breach without its evidence.

Three additions to v8.9, whose code is in base/ and is used where nothing changes:

repair   events that always occur together let a lost one be restored (repair.py)
breach   an approved role may learn "breach / no breach" from a checker that reads the
         whole log, never the evidence (breach.py)
comfort  "leaning satisfied" is never said where evidence is withheld or the visible log
         fails the check, and a rule nobody broke in training is not concluded satisfied
         without its evidence (gate.py)

logic/ holds the assumptions and invariants of v8.8. core/ holds what every version shared.
"""

VERSION = "9.0.0"
