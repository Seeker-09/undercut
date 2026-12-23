"""The race file the engine reads."""

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from test_quality import RESULT, official
from test_race import START, one_stopper, stint

from undercut_fit import cache, export, lane, quality

LANES = {("Melbourne", 2025): lane.Lane("out", in_ms=20_000, out_ms=2_100, pass_ms=4_000)}
RULES = {"sets": {"normal": {"HARD": 2, "MEDIUM": 3, "SOFT": 8}, "sprint": {"HARD": 2}}}


def store_with_a_race(tmp_path: Path) -> cache.Store:
    store = cache.Store(cache=tmp_path / "cache", manifests=tmp_path / "snapshots")
    raw = one_stopper(session_result=RESULT)
    race_day = {
        "meeting_key": 1279,
        "circuit_key": 10,
        "circuit_short_name": "Melbourne",
        "session_type": "Race",
        "session_name": "Race",
        "date_start": START.isoformat(),
    }
    practice = race_day | {
        "session_type": "Practice",
        "session_name": "Practice 1",
        "date_start": "2026-03-06T01:30:00+00:00",
    }
    for table, rows in raw.items():
        store.write("openf1", 2026, "11234", table, rows)
    store.write(
        "openf1",
        2026,
        "11230",
        "stints",
        [stint(1, 1, 8, "HARD"), stint(2, 9, 12, "HARD", age=8), stint(3, 13, 16, "SOFT")],
    )
    for table, rows in official().items():
        full = rows
        if table == "results":
            full = [r | {"grid": 2, "points": 25.0, "status": "Finished"} for r in rows]
        store.write("jolpica", 2026, "1", table, full)
    store.write_manifest(
        "openf1",
        2026,
        {
            "11230": practice | {"tables": {"stints": {"sha256": "b"}}},
            "11234": race_day | {"tables": {t: {"sha256": "a"} for t in raw}},
        },
    )
    store.write_manifest(
        "jolpica",
        2026,
        {
            "1": {
                "race": "Australian Grand Prix",
                "date": "2026-03-08",
                "tables": {t: {"sha256": "c"} for t in official()},
            }
        },
    )
    return store


@pytest.fixture
def built(tmp_path: Path) -> dict[str, Any]:
    store = store_with_a_race(tmp_path)
    (key,) = quality.grands_prix(store)
    race_file = export.race_file(store, key, RULES, LANES)
    assert race_file is not None
    return race_file


def test_a_race_file_holds_the_race_and_what_it_was_built_from(built: dict[str, Any]) -> None:
    assert built["id"] == "2026-01"
    assert built["name"] == "Australian Grand Prix"
    assert built["laps"] == 6
    assert built["inputs"]["openf1 11234 laps"] == "a"
    assert built["cars"][0]["grid"] == 2
    assert built["cars"][0]["laps"][2] == {
        "n": 3,
        "end_ms": 275000,
        "time_ms": 95000,
        "tyre": "MEDIUM",
        "age": 2,
        "in": True,
        "entry_ms": 254500,
        "exit_ms": 277000,
    }
    assert built["cars"][0]["laps"][3]["new_tyres"]


def test_the_outcome_sits_apart_from_what_the_pit_wall_could_see(built: dict[str, Any]) -> None:
    assert built["result"] == [
        {"number": 63, "position": 1, "points": 25.0, "laps": 6, "status": "Finished"}
    ]
    assert "position" not in json.dumps(built["cars"])


def test_the_entry_to_line_time_is_the_circuits_for_a_car_that_stays_out(
    built: dict[str, Any],
) -> None:
    assert built["entry_to_line_ms"] == 4_000


def test_a_stop_off_the_line_is_put_back_in_the_file(tmp_path: Path) -> None:
    store = store_with_a_race(tmp_path)
    late = [
        r | {"date": (START + dt.timedelta(seconds=300)).isoformat()}
        for r in store.read("openf1", 2026, "11234", "pit")
    ]
    store.write("openf1", 2026, "11234", "pit", late)
    (key,) = quality.grands_prix(store)
    race_file = export.race_file(store, key, RULES, LANES)
    assert race_file is not None
    assert race_file["cars"][0]["laps"][2]["exit_ms"] == 275_000 + 2_100


def test_a_circuit_never_measured_is_left_out_and_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = store_with_a_race(tmp_path)
    keys = list(quality.grands_prix(store))
    monkeypatch.setattr(lane, "load", lambda: LANES)
    assert export.write_races(store, keys) == (["2026-01"], [])
    monkeypatch.setattr(lane, "load", dict)
    assert export.write_races(store, keys) == (
        [],
        ["2026 Melbourne: its pit lane was never measured"],
    )


def test_sets_opened_before_the_race_are_gone(built: dict[str, Any]) -> None:
    # Practice opened one new hard and one new soft; the second hard stint was the same set.
    assert built["cars"][0]["new_sets"] == {"HARD": 1, "MEDIUM": 3, "SOFT": 7}


def test_a_race_with_no_clock_is_left_out(tmp_path: Path) -> None:
    store = store_with_a_race(tmp_path)
    laps = [r | {"date_start": None} for r in store.read("openf1", 2026, "11234", "laps")]
    store.write("openf1", 2026, "11234", "laps", laps)
    (key,) = quality.grands_prix(store)
    assert export.race_file(store, key, RULES, LANES) is None
