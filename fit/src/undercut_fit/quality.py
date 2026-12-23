"""The data-quality report: what each source got wrong in every race, and what was done about it."""

import datetime as dt
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from undercut_fit import lane, race
from undercut_fit.cache import Row, Store

RACE_TABLES = (
    "drivers",
    "laps",
    "stints",
    "pit",
    "race_control",
    "weather",
    "session_result",
)
OFFICIAL_TABLES = ("results", "laps", "pitstops")

LAP_SLACK_MS = 100
"""Two sources' times for one lap are the same if they are this close."""

REPAIRS = {
    "stint moved a lap": "tyre change filed a lap off; moved to the out-lap",
    "stop on the wrong lap": "stop filed under a lap run at another time; placed by its clock",
    "stop missing from the pit table": "stop kept from the out-lap flag, its pit lane time unknown",
    "pit row with no stop": "pit lane time with no out-lap near it; ignored",
    "pit clock off the line": "pit row timed late or early; moved to where that lane always is",
    "stop with no tyre change": "a drive-through, or a change nobody filed; tyres carried on",
    "tyre change with no stop": "new tyres with no out-lap (a red flag, mostly); taken as filed",
    "lap with no time": "timed from the next lap's start",
    "lap with no start": "started at the end of the lap before",
    "lap time against the clock": "lap time does not fit the line crossings; the crossings win",
    "line crossing misfiled": "the laps on both sides agree on another moment; put there",
    "missing lap": "filled from the lines either side; two in a row are left out",
    "no tyres recorded": "car kept, its tyres unknown",
    "compound unknown": "car kept, those laps are not fitted",
    "official stop OpenF1 lacks": "not used: the race is built from OpenF1",
    "stop the official list lacks": "kept",
    "lap time the sources disagree on": "OpenF1's is used",
    "finish the sources disagree on": "the official one is used",
    "lap 1 of no car has a start": "race left out",
}
"""Every fault the report can name, and what is done about it."""


@dataclass(frozen=True)
class RaceKey:
    """One grand prix: its season, OpenF1 session, official round and circuit."""

    year: int
    session: str
    round: str | None
    circuit: str


def grands_prix(store: Store) -> Iterator[RaceKey]:
    """List every cached grand prix (sprints have no official lap list to check against)."""
    for year in store.years("openf1"):
        rounds = {entry["date"]: n for n, entry in store.manifest("jolpica", year).items()}
        for session, facts in store.manifest("openf1", year).items():
            if facts["session_name"] == "Race" and set(RACE_TABLES) <= set(facts["tables"]):
                # The official date is local, OpenF1's is UTC: a night race can differ by a day.
                day = dt.datetime.fromisoformat(facts["date_start"]).date()
                near = (str(day + dt.timedelta(days=d)) for d in (0, -1, 1))
                number = next((rounds[d] for d in near if d in rounds), None)
                yield RaceKey(year, session, number, facts["circuit_short_name"])


def read_race(store: Store, key: RaceKey) -> race.Tables:
    """Read a race's OpenF1 tables."""
    return {t: store.read("openf1", key.year, key.session, t) for t in RACE_TABLES}


def read_official(store: Store, key: RaceKey) -> race.Tables | None:
    """Read a race's official tables; None when the round was not pulled."""
    if key.round is None or not all(
        store.has("jolpica", key.year, key.round, t) for t in OFFICIAL_TABLES
    ):
        return None
    return {t: store.read("jolpica", key.year, key.round, t) for t in OFFICIAL_TABLES}


def compare(
    tables: race.Tables, official: race.Tables | None, pit_lane: lane.Lane | None = None
) -> dict[str, int]:
    """Count a race's faults: what had to be repaired, and where the two sources disagree."""
    try:
        built, issues = race.assemble(tables)
    except race.UnusableError:
        return {"lap 1 of no car has a start": 1}
    if pit_lane is not None:
        issues += lane.settle(built, pit_lane)
    faults = Counter(issue.kind for issue in issues)
    if official is not None:
        number = {r["driverId"]: r["number"] for r in official["results"]}
        faults.update(_stops(built, official["pitstops"], number))
        faults.update(_laps(built, official["laps"], number))
        finish = {r["driver_number"]: r["position"] for r in tables["session_result"]}
        faults["finish the sources disagree on"] = sum(
            finish.get(r["number"]) not in {None, r["position"]} for r in official["results"]
        )
    return {kind: count for kind, count in faults.items() if count}


def _stops(built: race.Race, rows: list[Row], number: dict[str, int]) -> dict[str, int]:
    ours = {(car.number, lap.number) for car in built.cars for lap in car.laps if lap.pit_in}
    theirs = {(number[r["driverId"]], r["lap"]) for r in rows if r["driverId"] in number}
    return {
        "official stop OpenF1 lacks": len(theirs - ours),
        "stop the official list lacks": len(ours - theirs),
    }


def _laps(built: race.Race, rows: list[Row], number: dict[str, int]) -> dict[str, int]:
    ours = {(car.number, lap.number): lap.time_ms for car in built.cars for lap in car.laps}
    apart = 0
    for row in rows:
        # Lap 1 is timed from the lights in one source and from the grid slot in the other.
        mine = ours.get((number.get(row["driverId"], -1), row["lap"]))
        if row["lap"] > 1 and mine is not None:
            apart += abs(mine - lap_ms(row["time"])) > LAP_SLACK_MS
    return {"lap time the sources disagree on": apart}


def lap_ms(text: str) -> int:
    """Read a lap time written as minutes:seconds.thousandths, hours in front if it needs them."""
    whole, thousandths = text.split(".")
    seconds = 0
    for part in whole.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds * 1000 + int(thousandths.ljust(3, "0"))


def report(store: Store, lanes: lane.Lanes) -> str:
    """Write the report over every cached grand prix."""
    totals: Counter[str] = Counter()
    races: Counter[str] = Counter()
    lines = []
    for key in grands_prix(store):
        pit_lane = lane.nearest(lanes, key.circuit, key.year)
        faults = compare(read_race(store, key), read_official(store, key), pit_lane)
        totals.update(faults)
        races.update(faults.keys())
        named = ", ".join(f"{n} {kind}" for kind, n in sorted(faults.items())) or "none"
        lines.append(f"| {key.year} | {key.circuit} | {key.round or 'none'} | {named} |")
    kinds = [
        f"| {kind} | {totals[kind]} | {races[kind]} | {REPAIRS[kind]} |"
        for kind in sorted(totals, key=lambda k: (-races[k], k))
    ]
    clean = sum(line.endswith("| none |") for line in lines)
    head = (
        "# What the sources got wrong\n\n"
        "Written by `uv --directory fit run python -m undercut_fit quality` from the cached pull;\n"
        "not edited by hand. OpenF1 is the main source, Jolpica's official lists the second\n"
        "opinion.\n\n"
        f"{len(lines)} races, {clean} with nothing wrong.\n\n"
        "## By fault\n\n| Fault | Times | Races | What is done |\n|---|---|---|---|\n"
    )
    by_race = "\n\n## By race\n\n| Season | Circuit | Round | Faults |\n|---|---|---|---|\n"
    return head + "\n".join(kinds) + by_race + "\n".join(lines) + "\n"
