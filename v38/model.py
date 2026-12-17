"""Typed observations. Internal row keys are for citations, never for order inference."""

import math
from dataclasses import dataclass

import pandas as pd

from src.kg import loan_workflow as wf
from src.loan_v3 import common, d4
from v37 import policy

from . import CODES, PLAN

CREATE = d4.CREATE
CREATED = "O_Created"
SENT = wf.SENT
ONLINE = wf.ONLINE
ACCEPT = d4.ACCEPT
CANCEL = "O_Cancelled"
DAY = 86400 * 10**9
MAIN = wf.CHANNELS[0]
CONTRACTS = {k: r for k, r in policy.catalog().items() if k in CODES}
if tuple(CONTRACTS) != CODES or PLAN["channels"] != list(wf.CHANNELS):
    raise ValueError("Unrecognized graph contract")


@dataclass(frozen=True, slots=True)
class Event:
    pos: int
    act: str
    time: int | None
    eid: str | None
    offer: str | None
    life: str
    terms: float | None
    score: float | None

    @property
    def owner(self):
        return self.eid if self.act == CREATE else self.offer

    def signature(self):
        return (
            self.act,
            self.time,
            self.eid,
            self.offer,
            self.life,
            self.terms,
            self.score,
        )

    def raw(self):
        return {
            wf.ACT: self.act,
            wf.TIME: pd.Timestamp(self.time, unit="ns", tz="UTC")
            if self.time is not None
            else pd.NaT,
            "EventID": self.eid,
            "OfferID": self.offer,
            d4.LIFE: self.life,
            "NumberOfTerms": self.terms,
            "CreditScore": self.score,
        }


def number(value):
    if not pd.api.types.is_scalar(value) or pd.isna(value) or isinstance(value, bool):
        return None
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError, OverflowError):
        return None


def parse(i, e):
    dt = pd.to_datetime(e.get(wf.TIME), errors="coerce")
    if not isinstance(e.get(wf.ACT), str) or not e[wf.ACT].strip():
        raise ValueError("Invalid activity")
    time = None if pd.isna(dt) or dt.tzinfo is None else int(dt.value)
    return Event(
        i,
        e[wf.ACT],
        time,
        d4.clean(e.get("EventID")),
        d4.clean(e.get("OfferID")),
        (d4.clean(e.get(d4.LIFE)) or "").lower(),
        number(e.get("NumberOfTerms")),
        number(e.get("CreditScore")),
    )


def load(path, expected_sha, ids=None):
    frame = pd.read_parquet(common.check_sha(path, expected_sha)).reset_index(drop=True)
    if ids is not None:
        frame = frame.loc[frame[wf.CASE].isin(ids)]
    if frame.empty or frame[wf.CASE].isna().any():
        raise ValueError("No application or empty log")
    logs = {}
    for cid, part in frame.groupby(wf.CASE, sort=False, observed=True):
        key = str(cid).strip()
        if not key or key in logs:
            raise ValueError("Ambiguous application")
        if any(
            col in part and part[col].nunique(dropna=False) > 1
            for col in ("source", "version")
        ):
            raise ValueError("Mixed source versions")
        logs[key] = tuple(
            parse(i, e)
            for i, e in zip(part.index, part.to_dict("records"), strict=True)
        )
    if ids is not None and set(logs) != set(ids):
        raise ValueError("Incomplete selection")
    common.check_sha(path, expected_sha)
    return logs


def activities(name, channel):
    if channel not in wf.CHANNELS:
        raise ValueError("Unknown delivery channel")
    return (SENT, ONLINE) if name == SENT and channel == "either" else (name,)


def definition(k, channel=MAIN):
    r = CONTRACTS[k]
    rev = r.template.endswith("Precedence")
    return (
        activities(r.b if rev else r.a, channel),
        activities(r.a if rev else r.b, channel),
        rev,
    )


def chronological(e):
    return (e.time is None, e.time or 0, e.pos)
