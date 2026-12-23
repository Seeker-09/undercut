"""The laps worth learning from: green, dry, in clear air, neither into nor out of the pits.

Everything here reads race files (`export.py`), so the fits see exactly what the engine sees.
"""

from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import numpy as np
from numpy.typing import NDArray

type RaceFile = dict[str, Any]
type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]

SLICKS = ("SOFT", "MEDIUM", "HARD")
WET = ("INTERMEDIATE", "WET")

REFERENCE_LAP_S = 90.0
"""Lap times are scaled to a 90 s lap, so a tenth means the same at Monaco and at Spa."""

REFERENCE_LAPS = 57.0
"""Laps are scaled to a 57-lap race: every race is about 305 km, so this is a scale by distance."""

CLEAR_AIR_S = 1.2
"""Closer than this at the line, a car was held up and its lap says little about its pace."""

SLOW_LAP = 1.03
"""A lap this far over the car's median had a mistake, a yellow flag or a problem in it."""

AFTER_CAUTION_MS = 100_000
"""About one lap: the lap after a caution is run in a queue."""


@dataclass(frozen=True)
class Laps:
    """Clean laps as columns."""

    car: Ints
    number: Ints
    tyre: Ints
    age: Ints
    time_s: Floats
    base_s: float
    """The race's median clean lap."""

    def __len__(self) -> int:
        """Count the laps."""
        return len(self.car)


def cautions(race: RaceFile) -> list[tuple[int, int, str]]:
    """List when the track was not green: from, to and what it was."""
    track = race["track"]
    ends = [change["t_ms"] for change in track[1:]] + [2**62]
    return [
        (change["t_ms"], end, change["status"])
        for change, end in zip(track, ends, strict=True)
        if change["status"] != "green"
    ]


def gaps_ahead(race: RaceFile) -> dict[tuple[int, int], tuple[int, int]]:
    """For each lap and car, the car ahead at the line and the gap to it in milliseconds."""
    lines: dict[int, list[tuple[int, int]]] = {}
    for car in race["cars"]:
        for lap in car["laps"]:
            lines.setdefault(lap["n"], []).append((lap["end_ms"], car["number"]))
    ahead = {}
    for number, line in lines.items():
        line.sort()
        for (first_ms, first), (then_ms, then) in pairwise(line):
            ahead[number, then] = (first, then_ms - first_ms)
    return ahead


def is_green(lap: dict[str, Any], slow: list[tuple[int, int, str]]) -> bool:
    """Say whether a lap ran wholly under green, clear of the queue behind a caution."""
    begun = lap["end_ms"] - lap["time_ms"]
    return not any(a < lap["end_ms"] and b + AFTER_CAUTION_MS > begun for a, b, _ in slow)


def is_racing(lap: dict[str, Any]) -> bool:
    """Say whether a lap was timed, dry and at speed: not lap 1 or 2, not in or out of the pits."""
    return bool(
        lap["n"] > 2  # noqa: PLR2004 (the field is still nose to tail on lap 2)
        and lap["time_ms"]
        and not lap.get("in")
        and not lap.get("out")
        and lap["tyre"] in SLICKS
    )


def was_wet(race: RaceFile) -> bool:
    """Say whether anyone raced on wet tyres: a drying track hides everything else."""
    return any(lap["tyre"] in WET for car in race["cars"] for lap in car["laps"])


def clean(race: RaceFile) -> Laps:
    """Pick out a race's clean laps."""
    slow = cautions(race)
    ahead = gaps_ahead(race)
    rows = []
    for car in race["cars"]:
        mine = [lap for lap in car["laps"] if is_racing(lap) and is_green(lap, slow)]
        if not mine:
            continue
        limit = float(np.median([lap["time_ms"] for lap in mine])) * SLOW_LAP
        for lap in mine:
            gap = ahead.get((lap["n"], car["number"]), (0, 2**62))[1] / 1000
            if lap["time_ms"] <= limit and gap > CLEAR_AIR_S:
                tyre = SLICKS.index(lap["tyre"])
                rows.append((car["number"], lap["n"], tyre, lap["age"], lap["time_ms"]))
    table = np.array(rows, dtype=np.int64).reshape(-1, 5)
    time_s = table[:, 4] / 1000
    base = float(np.median(time_s)) if rows else REFERENCE_LAP_S
    return Laps(table[:, 0], table[:, 1], table[:, 2], table[:, 3], time_s, base)
