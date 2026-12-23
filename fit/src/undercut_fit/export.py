"""Write each race as one file the engine reads: what the timing screens showed, times in ms.

What only the end of the race told (the finishing order) sits in its own `result` block, which the
engine's race state never sees. The files are built from the raw pull, so they stay in the cache.
"""

import json
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from undercut_fit import lane, race
from undercut_fit.cache import REPO, Manifest, Row, Store
from undercut_fit.quality import RACE_TABLES, RaceKey, read_official, read_race

SCHEMA = 3


class UnmeasuredError(Exception):
    """A race at a circuit whose pit lane no season has measured: its stops cannot be checked."""


def rules(year: int) -> dict[str, Any]:
    """Read a season's rules."""
    path = REPO / "data" / "rules" / f"{year}.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def race_path(store: Store, race_id: str) -> Path:
    """Name a race's file."""
    return store.cache / "races" / f"{race_id}.json"


def race_file(
    store: Store, key: RaceKey, season: dict[str, Any], lanes: lane.Lanes
) -> dict[str, Any] | None:
    """Build a race's file; None when it has no official result or no clock."""
    official = read_official(store, key)
    if official is None or key.round is None:
        return None
    try:
        built, _ = race.assemble(read_race(store, key))
    except race.UnusableError:
        return None
    pit_lane = lane.nearest(lanes, key.circuit, key.year)
    if pit_lane is None:
        raise UnmeasuredError
    lane.settle(built, pit_lane)
    manifest = store.manifest("openf1", key.year)
    facts = manifest[key.session]
    entry = store.manifest("jolpica", key.year)[key.round]
    results = {r["number"]: r for r in official["results"]}
    event = season.get("events", {}).get(entry["race"], {})
    sets = _new_sets(store, key.year, manifest, facts, season["sets"], event)
    inputs = {f"openf1 {key.session} {t}": facts["tables"][t]["sha256"] for t in RACE_TABLES}
    inputs |= {f"jolpica {key.round} {t}": e["sha256"] for t, e in entry["tables"].items()}
    return {
        "schema": SCHEMA,
        "id": f"{key.year}-{int(key.round):02d}",
        "season": key.year,
        "round": int(key.round),
        "name": entry["race"],
        "circuit": key.circuit,
        "date": entry["date"],
        "laps": max(r["laps"] for r in official["results"]),
        "entry_to_line_ms": pit_lane.pass_ms,
        "inputs": inputs,
        "cars": [
            {
                "number": car.number,
                "code": car.code,
                "team": car.team,
                # A pit lane start is grid 0 in the official list: behind everyone.
                "grid": results.get(car.number, {}).get("grid") or len(built.cars),
                "new_sets": sets.get(car.number, {}),
                "laps": _laps(car),
            }
            for car in built.cars
        ],
        "track": [{"t_ms": s.t_ms, "status": s.status} for s in built.track],
        "pit_closed": [{"from_ms": c.from_ms, "to_ms": c.to_ms} for c in built.pit_closed],
        "weather": [
            {"t_ms": w.t_ms, "track_c": w.track_c, "air_c": w.air_c, "rain": w.rain}
            for w in built.weather
        ],
        "result": [
            {k: r[k] for k in ("number", "position", "points", "laps", "status")}
            for r in official["results"]
        ],
    }


def _laps(car: race.Car) -> list[Row]:
    rows = []
    for lap in car.laps:
        row: Row = {
            "n": lap.number,
            "end_ms": lap.end_ms,
            "time_ms": lap.time_ms,
            "tyre": lap.compound,
            "age": lap.age,
        }
        if lap.pit_in:
            row["in"] = True
            row["entry_ms"] = lap.entry_ms
        if lap.exit_ms is not None:
            row["exit_ms"] = lap.exit_ms
        if lap.pit_out:
            row["out"] = True
        if lap.new_tyres:
            row["new_tyres"] = True
        rows.append(row)
    return rows


def _new_sets(  # noqa: PLR0913, PLR0917 (one lookup, six places it reads from)
    store: Store,
    year: int,
    manifest: Manifest,
    race_day: Row,
    allocation: dict[str, dict[str, int]],
    event: dict[str, Any],
) -> dict[int, dict[str, int]]:
    """Count each car's unused sets on the grid: the allocation less the sets it opened."""
    before = [
        (session, facts)
        for session, facts in manifest.items()
        if facts["meeting_key"] == race_day["meeting_key"]
        and facts["date_start"] < race_day["date_start"]
        and "stints" in facts["tables"]
    ]
    sprint = any(facts["session_name"] == "Sprint" for _, facts in before)
    given = event.get("sets") or allocation["sprint" if sprint else "normal"]
    left: dict[int, dict[str, int]] = {}
    for session, _ in before:
        for stint in store.read("openf1", year, session, "stints"):
            mine = left.setdefault(stint["driver_number"], dict(given))
            if stint["tyre_age_at_start"] == 0 and stint["compound"] in mine:
                mine[stint["compound"]] = max(0, mine[stint["compound"]] - 1)
    return left


def write_races(store: Store, keys: list[RaceKey]) -> tuple[list[str], list[str]]:
    """Write every race's file; return their ids, and the races left out with the reason."""
    lanes = lane.load()
    seasons = {year: rules(year) for year in {key.year for key in keys}}
    written, left_out = [], []
    for key in keys:
        try:
            built = race_file(store, key, seasons[key.year], lanes)
        except UnmeasuredError:
            left_out.append(f"{key.year} {key.circuit}: its pit lane was never measured")
            continue
        if built is None:
            continue
        path = race_path(store, built["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(built, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(built["id"])
    return written, left_out


def measure_lanes(store: Store, keys: list[RaceKey]) -> lane.Lanes:
    """Measure every circuit's pit lane from these races' stops."""

    def assembled() -> Iterator[tuple[str, int, race.Race]]:
        for key in keys:
            try:
                yield key.circuit, key.year, race.assemble(read_race(store, key))[0]
            except race.UnusableError:
                continue

    return lane.gather(assembled())
