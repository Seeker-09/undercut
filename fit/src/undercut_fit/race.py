"""One race put together from the raw tables, with every repair named.

The tables disagree in ways that would quietly wreck a fit: at some tracks every stint starts a lap
early, some stops are filed under a lap run an hour later, some laps have no time. The out-lap flag
is the one thing that agreed with the official stop list in every race checked, so stops are built
from it and the other tables are lined up to it. Nothing is repaired silently: each repair is an
`Issue`, and the data-quality report counts them.

Times are whole milliseconds from the first car's lap 1 start, so the engine reads the same numbers
on every machine.
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import pairwise

from undercut_fit.cache import Row

type Tables = dict[str, list[Row]]

CLOCK_SLACK_MS = 1500
"""How far a lap's time may sit from the gap between line crossings before one of them is wrong."""

LANE_WINDOW_MS = 90_000
"""A pit row belongs to the stop whose line crossing is nearest its time in the lane, up to this."""

VSC_TAIL_MS = 10_000
"""A virtual safety car ends 10 to 15 seconds after "VSC ENDING"; the early end of that."""


class UnusableError(Exception):
    """A race whose tables cannot be put on one clock."""


@dataclass(frozen=True)
class Issue:
    """One thing a source got wrong, or left out."""

    kind: str
    driver: int
    lap: int | None = None


@dataclass
class Lap:
    """One lap as run: when it ended, how long it took and what it was run on."""

    number: int
    end_ms: int
    time_ms: int | None
    compound: str = "UNKNOWN"
    age: int = 0
    pit_in: bool = False
    pit_out: bool = False
    new_tyres: bool = False
    entry_ms: int | None = None
    """When it entered the pit lane, on a lap it pitted at the end of; known with `exit_ms`."""
    exit_ms: int | None = None


@dataclass
class Car:
    """One car's race."""

    number: int
    code: str
    team: str
    laps: list[Lap]


@dataclass(frozen=True)
class Status:
    """The track's state from `t_ms` on: green, sc, sc_ending, vsc or red."""

    t_ms: int
    status: str


@dataclass(frozen=True)
class Closure:
    """A spell with the pit lane's entry closed; `to_ms` is None where it never opened again."""

    from_ms: int
    to_ms: int | None


@dataclass(frozen=True)
class Weather:
    """A weather reading."""

    t_ms: int
    track_c: float
    air_c: float
    rain: bool


@dataclass
class Race:
    """A race, as the timing screens showed it."""

    cars: list[Car]
    track: list[Status]
    pit_closed: list[Closure]
    weather: list[Weather]


@dataclass
class _Clock:
    """Turns the sources' timestamps into milliseconds from the start."""

    zero: dt.datetime

    def ms(self, stamp: str) -> int:
        return round((dt.datetime.fromisoformat(stamp) - self.zero) / dt.timedelta(milliseconds=1))


@dataclass
class _Build:
    clock: _Clock
    issues: list[Issue] = field(default_factory=list)

    def note(self, kind: str, driver: int, lap: int | None = None) -> None:
        self.issues.append(Issue(kind, driver, lap))


def assemble(tables: Tables) -> tuple[Race, list[Issue]]:
    """Put a race together from its OpenF1 tables."""
    starts = [r["date_start"] for r in tables["laps"] if r["lap_number"] == 1 and r["date_start"]]
    if not starts:
        msg = "no car has a lap 1 start, so the race has no clock"
        raise UnusableError(msg)
    build = _Build(_Clock(min(map(dt.datetime.fromisoformat, starts))))
    cars = []
    for driver in sorted(tables["drivers"], key=lambda r: int(r["driver_number"])):
        number = driver["driver_number"]
        laps = _laps(build, number, _of(number, tables["laps"]))
        if not laps:
            continue
        _tyres(build, number, laps, _of(number, tables["stints"]))
        _lanes(build, number, laps, _of(number, tables["pit"]))
        code = driver.get("name_acronym") or str(number)
        cars.append(Car(number, code, driver.get("team_name") or "", laps))
    leader: dict[int, int] = {}
    for lap in (lap for car in cars for lap in car.laps):
        leader[lap.number] = min(lap.end_ms, leader.get(lap.number, lap.end_ms))
    weather = [
        Weather(
            build.clock.ms(r["date"]),
            float(r["track_temperature"]),
            float(r["air_temperature"]),
            bool(r["rainfall"]),
        )
        for r in sorted(tables["weather"], key=lambda r: str(r["date"]))
    ]
    track = _track(build.clock, tables["race_control"], sorted(leader.values()))
    closed = _pit_closed(build.clock, tables["race_control"])
    return Race(cars, track, closed, weather), build.issues


def _of(driver: int, rows: Iterable[Row]) -> list[Row]:
    return [r for r in rows if r["driver_number"] == driver]


def _laps(build: _Build, driver: int, rows: list[Row]) -> list[Lap]:
    """Put a driver's laps on the race clock, taking a missing time or start from its neighbours."""
    rows = sorted(rows, key=lambda r: int(r["lap_number"]))
    start = {r["lap_number"]: build.clock.ms(r["date_start"]) for r in rows if r["date_start"]}
    _straighten(build, driver, start, rows)
    laps: list[Lap] = []
    for row in rows:
        number = row["lap_number"]
        if laps and number > laps[-1].number + 1:
            before = laps[-1]
            build.note("missing lap", driver, before.number + 1)
            if number == before.number + 2 and number in start:
                end = start[number]
                laps.append(Lap(before.number + 1, end, end - before.end_ms))
        begun = start.get(number)
        if begun is None:
            build.note("lap with no start", driver, number)
            if laps and laps[-1].number == number - 1:
                begun = laps[-1].end_ms
        timed = _timed(build, row, begun, start.get(number + 1))
        if timed is None:
            continue
        end, time = timed
        laps.append(Lap(number, end, time, pit_out=bool(row["is_pit_out_lap"]) and number > 1))
    for lap, following in pairwise(laps):
        lap.pit_in = following.pit_out and following.number == lap.number + 1
    return laps


def _straighten(build: _Build, driver: int, start: dict[int, int], rows: list[Row]) -> None:
    """Put back a line crossing that the laps on both sides of it say was elsewhere."""
    time = {
        r["lap_number"]: round(r["lap_duration"] * 1000)
        for r in rows
        if r["lap_duration"] is not None
    }
    for n in sorted(start):
        if not {n, n + 1} <= time.keys() or not {n + 1, n + 2} <= start.keys():
            continue
        due = start[n] + time[n]
        after = due + time[n + 1]
        if abs(start[n + 1] - due) > CLOCK_SLACK_MS >= abs(start[n + 2] - after):
            build.note("line crossing misfiled", driver, n)
            start[n + 1] = due


def _timed(
    build: _Build, row: Row, begun: int | None, next_start: int | None
) -> tuple[int, int | None] | None:
    """Work out a lap's end and time; None for a lap that never reached the line."""
    driver, number = row["driver_number"], row["lap_number"]
    if row["lap_duration"] is None:
        # A car that stops out on track has an unfinished last lap: not a fault in the data.
        if next_start is None:
            return None
        build.note("lap with no time", driver, number)
        return next_start, None if begun is None else next_start - begun
    time = round(row["lap_duration"] * 1000)
    if next_start is None:
        return None if begun is None else (begun + time, time)
    if begun is not None and abs(next_start - begun - time) > CLOCK_SLACK_MS:
        build.note("lap time against the clock", driver, number)
        time = next_start - begun
    return next_start, time


def _tyres(build: _Build, driver: int, laps: list[Lap], rows: list[Row]) -> None:
    """Give each lap its tyres, moving stints that start a lap off to the out-lap they belong to."""
    stints = sorted(
        (r for r in rows if r["lap_start"] is not None), key=lambda r: int(r["lap_start"])
    )
    if not stints:
        build.note("no tyres recorded", driver)
        return
    outs = [lap.number for lap in laps if lap.pit_out]
    begins: dict[int, Row] = {laps[0].number: stints[0]}
    for stint in stints[1:]:
        said = stint["lap_start"]
        out = min(
            (n for n in outs if abs(n - said) <= 1 and n not in begins),
            key=lambda n: abs(n - said),
            default=None,
        )
        if out is None:
            build.note("tyre change with no stop", driver, said)
            begins[said] = stint
        else:
            if out != said:
                build.note("stint moved a lap", driver, out)
            begins[out] = stint
    for out in outs:
        if out not in begins:
            build.note("stop with no tyre change", driver, out - 1)
    stint, since = stints[0], laps[0].number
    for lap in laps:
        if lap.number in begins and lap is not laps[0]:
            stint, since = begins[lap.number], lap.number
            lap.new_tyres = True
        lap.compound = stint["compound"] or "UNKNOWN"
        lap.age = (stint["tyre_age_at_start"] or 0) + lap.number - since
    if any(lap.compound == "UNKNOWN" for lap in laps):
        build.note("compound unknown", driver)


def _lanes(build: _Build, driver: int, laps: list[Lap], rows: list[Row]) -> None:
    """Give each stop its time in the pit lane, matched by the clock and not by the lap named."""
    stops = [lap for lap in laps if lap.pit_in]
    unused = list(rows)
    for into in stops:
        apart = {id(r): _apart(build.clock, r, into.end_ms) for r in unused}
        row = min(unused, key=lambda r: apart[id(r)], default=None)
        if row is None or apart[id(row)] > LANE_WINDOW_MS:
            build.note("stop missing from the pit table", driver, into.number)
            continue
        unused.remove(row)
        # Where the timing line sits before the pit boxes, the source names the out-lap: both count.
        if row["lap_number"] not in {into.number, into.number + 1}:
            build.note("stop on the wrong lap", driver, into.number)
        if row["lane_duration"] is not None:
            into.exit_ms = build.clock.ms(row["date"])
            into.entry_ms = into.exit_ms - round(row["lane_duration"] * 1000)
    for row in unused:
        build.note("pit row with no stop", driver, row["lap_number"])


def _apart(clock: _Clock, row: Row, crossing_ms: int) -> int:
    """How far a line crossing is from a pit row's time in the lane; the row's clock is the exit."""
    exit_ms = clock.ms(row["date"])
    entry_ms = exit_ms - round((row["lane_duration"] or 0) * 1000)
    return max(entry_ms - crossing_ms, crossing_ms - exit_ms, 0)


def _turn(track: list[Status], t_ms: int, status: str) -> None:
    """Change the track's state; a deployment before the last one's planned end cancels that end."""
    while len(track) > 1 and track[-1].t_ms >= t_ms:
        track.pop()
    if track[-1].status != status:
        track.append(Status(t_ms, status))


def _safety_car(track: list[Status], t_ms: int, message: str, leader_crossings: list[int]) -> None:
    """Follow one safety car or virtual safety car message."""
    virtual = message.startswith(("VSC", "VIRTUAL"))
    if message.endswith("DEPLOYED"):
        _turn(track, t_ms, "vsc" if virtual else "sc")
    elif virtual and message.endswith("ENDING"):
        _turn(track, t_ms + VSC_TAIL_MS, "green")
    elif message.endswith("IN THIS LAP"):
        _turn(track, t_ms, "sc_ending")
        restart = next((c for c in leader_crossings if c > t_ms), None)
        if restart is not None:
            _turn(track, restart, "green")


def _pit_closed(clock: _Clock, rows: list[Row]) -> list[Closure]:
    """Read when the pit lane's entry was closed out of race control's messages."""
    spells: list[Closure] = []
    for row in sorted(rows, key=lambda r: str(r["date"])):
        shut = bool(spells) and spells[-1].to_ms is None
        message = (row["message"] or "").strip()
        if message == "PIT LANE ENTRY CLOSED" and not shut:
            spells.append(Closure(clock.ms(row["date"]), None))
        elif message == "PIT LANE ENTRY OPEN" and shut:
            spells[-1] = Closure(spells[-1].from_ms, clock.ms(row["date"]))
    return spells


def _track(clock: _Clock, rows: list[Row], leader_crossings: list[int]) -> list[Status]:
    """Read the track's state out of race control's messages."""
    track = [Status(0, "green")]
    for row in sorted(rows, key=lambda r: str(r["date"])):
        t_ms = clock.ms(row["date"])
        message = (row["message"] or "").strip()
        if t_ms < 0:
            continue
        if row["category"] == "SafetyCar":
            _safety_car(track, t_ms, message, leader_crossings)
        elif row["flag"] == "RED" or message == "SESSION ABORTED":
            _turn(track, t_ms, "red")
        elif track[-1].status == "red" and message in {"SESSION STARTED", "SESSION RESUMED"}:
            _turn(track, t_ms, "green")
    return track
