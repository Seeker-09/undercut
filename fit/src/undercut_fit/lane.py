"""Where each circuit's pit lane sits against the timing line, and stops whose clock is off it.

At one circuit one side of the lane is steady: from the entry to the line where the boxes are after
the line, from the line to the exit where they are before it (Melbourne, Monaco, Montreal). That
steady side is the check on every pit row's clock. In Melbourne 2026 most rows were seconds late,
one by more than a minute, while the times in the lane were right: such a row is moved so the
steady side is what it always is there.

The measured lanes are committed (`data/circuits.toml`), so one race can be rebuilt on its own. They
are the circuit's shape, which every team knows before a race, not something the race told.
"""

import tomllib
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import pairwise
from pathlib import Path
from statistics import median, quantiles
from typing import Any

from undercut_fit import race
from undercut_fit.cache import REPO

PATH = REPO / "data" / "circuits.toml"

FREE_STOP_MS = 120_000
"""A longer time in the lane than this is a wait under a red flag, not a stop."""

OFF_MS = 2_000
"""A steady side this far from the circuit's own is a clock that is wrong."""

WANDERS_MS = 1_000
"""A season whose better side is spread wider than this (its middle half) measures nothing."""

ENOUGH = 5

IN_THE_BOX_MS = 2_500
"""What a clean stop spends standing still."""

RACING_SHARE = 0.3
"""The pit lane's limit over the speed of a car racing past it: 80 km/h against about 270."""


@dataclass(frozen=True)
class Lane:
    """One circuit's pit lane in one season."""

    fixed: str
    """The steady side: "in" (entry to line) or "out" (line to exit)."""
    in_ms: int
    """Entry to line for a car that stops."""
    out_ms: int
    """Line to exit for a car that stops."""
    pass_ms: int
    """Pit entry to line for a car that stays out, at racing speed."""


@dataclass(frozen=True)
class Visit:
    """One stop: its time from the entry to the line, and from the line to the exit."""

    in_ms: int
    out_ms: int
    past_ms: int | None
    """What the lap times say a car staying out takes over the same stretch, on a green in-lap."""


type Lanes = dict[tuple[str, int], Lane]


def visits(built: race.Race) -> list[Visit]:
    """List a race's stops, red-flag waits left out."""
    found = []
    for car in built.cars:
        for before, lap in pairwise([None, *car.laps]):
            if lap is None or lap.entry_ms is None or lap.exit_ms is None:
                continue
            if lap.exit_ms - lap.entry_ms < FREE_STOP_MS:
                in_ms = lap.end_ms - lap.entry_ms
                slower = _slower(built, before, lap)
                past = None if slower is None else in_ms - slower
                found.append(Visit(in_ms, lap.exit_ms - lap.end_ms, past))
    return found


def _slower(built: race.Race, before: race.Lap | None, into: race.Lap) -> int | None:
    """How much slower a green in-lap was than the lap before: only its last stretch differs."""
    if before is None or not before.time_ms or not into.time_ms or before.pit_out:
        return None
    if not _green(built, before.end_ms - before.time_ms, into.end_ms):
        return None
    return into.time_ms - before.time_ms


def _green(built: race.Race, from_ms: int, to_ms: int) -> bool:
    """Whether the track was green all through a spell."""
    status = "green"
    for change in built.track:
        if change.t_ms <= from_ms:
            status = change.status
        elif change.t_ms < to_ms:
            return False
    return status == "green"


def measure(seen: Mapping[tuple[str, int], Sequence[Visit]]) -> Lanes:
    """Measure each circuit's lane in each season whose clock can be trusted."""
    spreads: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"in": [], "out": []})
    enough = {key: v for key, v in seen.items() if len(v) >= ENOUGH}
    for (circuit, _), stops in enough.items():
        spreads[circuit]["in"].append(_spread([v.in_ms for v in stops]))
        spreads[circuit]["out"].append(_spread([v.out_ms for v in stops]))
    lanes = {}
    for (circuit, year), stops in enough.items():
        sides = spreads[circuit]
        fixed = "in" if min(sides["in"]) <= min(sides["out"]) else "out"
        if _spread([v.in_ms if fixed == "in" else v.out_ms for v in stops]) > WANDERS_MS:
            continue
        in_ms = median(v.in_ms for v in stops)
        out_ms = median(v.out_ms for v in stops)
        # Two ways to tell, each of them short: the first where the lane cuts a corner the track
        # goes round, the second by what the driver loses braking for the lane.
        passes = [RACING_SHARE * (in_ms - (IN_THE_BOX_MS if fixed == "out" else 0))]
        past = [v.past_ms for v in stops if v.past_ms is not None]
        if len(past) >= ENOUGH:
            passes.append(median(past))
        lanes[circuit, year] = Lane(fixed, round(in_ms), round(out_ms), round(max(passes)))
    return lanes


def _spread(values: Sequence[int]) -> float:
    low, _, high = quantiles(values, n=4)
    return high - low


def nearest(lanes: Lanes, circuit: str, year: int) -> Lane | None:
    """Take the circuit's lane from the nearest season it could be measured in."""
    seasons = [y for c, y in lanes if c == circuit]
    if not seasons:
        return None
    return lanes[circuit, min(seasons, key=lambda y: (abs(y - year), y))]


def settle(built: race.Race, lane: Lane) -> list[race.Issue]:
    """Put right each stop whose clock is off the line; give one with no clock its usual entry."""
    issues = []
    for car in built.cars:
        for lap in car.laps:
            if not lap.pit_in:
                continue
            if lap.entry_ms is None or lap.exit_ms is None:
                lap.entry_ms = lap.end_ms - lane.in_ms
                continue
            inside = lap.exit_ms - lap.entry_ms
            entry = (
                lap.end_ms - lane.in_ms if lane.fixed == "in" else lap.end_ms + lane.out_ms - inside
            )
            if inside < FREE_STOP_MS and abs(entry - lap.entry_ms) > OFF_MS:
                issues.append(race.Issue("pit clock off the line", car.number, lap.number))
                lap.entry_ms, lap.exit_ms = entry, entry + inside
    return issues


def to_toml(lanes: Lanes) -> str:
    """Write the lanes down."""
    lines = [
        "# Measured by `uv --directory fit run python -m undercut_fit circuits`; not hand-edited.",
        "# fixed: the steady side of the lane; in_ms: entry to line; out_ms: line to exit;",
        "# pass_ms: pit entry to line for a car that stays out (fit/src/undercut_fit/lane.py).",
    ]
    for (circuit, year), lane in sorted(lanes.items()):
        facts = asdict(lane)
        lines += ["", f'["{circuit}".{year}]', f'fixed = "{facts.pop("fixed")}"']
        lines += [f"{name} = {ms}" for name, ms in facts.items()]
    return "\n".join(lines) + "\n"


def from_toml(text: str) -> Lanes:
    """Read them back."""
    raw: dict[str, dict[str, dict[str, Any]]] = tomllib.loads(text)
    return {(c, int(y)): Lane(**facts) for c, years in raw.items() for y, facts in years.items()}


def load(path: Path = PATH) -> Lanes:
    """Read the committed lanes."""
    return from_toml(path.read_text(encoding="utf-8"))


def gather(races: Iterable[tuple[str, int, race.Race]]) -> Lanes:
    """Measure the lanes of these races (circuit, season, race)."""
    seen: dict[tuple[str, int], list[Visit]] = defaultdict(list)
    for circuit, year, built in races:
        seen[circuit, year] += visits(built)
    return measure(seen)
