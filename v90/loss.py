"""Events lost together: an outage takes everything written in the same moments.

Repair relies on partners in the same instant, so this is where it could fail. `outage`
trains the release model. The KINDS measure it; those in UNSEEN never appear in training.
"""

from collections.abc import Callable
from random import Random

from .base import noise
from .core import sql as controls
from .core.graph import ACT
from .repair import SECOND, when

HOUR = 3600 * SECOND
COPIES = 8
TOGETHER = 2 * SECOND
SPANS = (1, 24, 24 * 7)  # hours


def instants(rows: list, rng: Random, count: int = 1) -> list:
    for _ in range(count):
        times = [t for r in rows if (t := when(r)) is not None]
        if not times:
            break
        lost = rng.choice(times)
        rows = [r for r in rows if (t := when(r)) is None or abs(t - lost) > TOGETHER]
    return rows


def window(rows: list, rng: Random) -> list:
    start = rng.choice([t for r in rows if (t := when(r)) is not None])
    end = start + rng.choice(SPANS) * HOUR
    return [r for r in rows if (t := when(r)) is None or not start <= t <= end]


def tail(rows: list, rng: Random) -> list:
    times = sorted(t for r in rows if (t := when(r)) is not None)
    end = times[rng.randrange(len(times) // 3, len(times))]
    return [r for r in rows if (t := when(r)) is None or t < end]


def _source(letter: str) -> Callable:
    return lambda rows, _: [r for r in rows if r[ACT][0] != letter]


KINDS = {
    "instant": instants,
    "three_instants": lambda rows, rng: instants(rows, rng, 3),
    "window": window,
    "tail": tail,
    "type": noise.lose_activity,
    "source_A": _source("A"),
    "source_O": _source("O"),
    "source_W": _source("W"),
}
UNSEEN = ("tail", "type", "source_A", "source_O", "source_W")


def outage(rows: list, rng: Random) -> list:
    """One to three instants or one window, sometimes with an ordinary edit on top."""
    rows = window(rows, rng) if rng.random() < 0.4 else instants(rows, rng, rng.choice((1, 1, 2, 3)))
    if len(rows) > 3 and rng.random() < 0.3:
        rows = rng.choice(noise.EDIT)(rows, rng)
    return controls.visible(rows)
