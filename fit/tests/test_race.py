"""Turning raw rows into one race: what is repaired, and that every repair is reported."""

import datetime as dt
from typing import Any

import pytest

from undercut_fit import race

START = dt.datetime(2026, 3, 8, 4, 0, tzinfo=dt.UTC)
Rows = list[dict[str, Any]]


def at(seconds: float) -> str:
    return (START + dt.timedelta(seconds=seconds)).isoformat()


def laps_of(driver: int, times: list[float], out_laps: tuple[int, ...] = ()) -> Rows:
    rows: Rows = []
    clock = 0.0
    for number, time in enumerate(times, start=1):
        rows.append(
            {
                "driver_number": driver,
                "lap_number": number,
                "date_start": at(clock),
                "lap_duration": time,
                "is_pit_out_lap": number in out_laps,
            }
        )
        clock += time
    return rows


def stint(number: int, first: int, last: int, compound: str, age: int = 0) -> dict[str, Any]:
    return {
        "driver_number": 63,
        "stint_number": number,
        "lap_start": first,
        "lap_end": last,
        "compound": compound,
        "tyre_age_at_start": age,
    }


def one_stopper(**changes: Rows) -> dict[str, Rows]:
    """One car, six laps of 90 s, pitting at the end of lap 3."""
    tables: dict[str, Rows] = {
        "drivers": [{"driver_number": 63, "name_acronym": "RUS", "team_name": "Mercedes"}],
        "laps": laps_of(63, [90, 90, 95, 105, 90, 90], out_laps=(4,)),
        "stints": [stint(1, 1, 3, "MEDIUM"), stint(2, 4, 6, "HARD", age=2)],
        "pit": [{"driver_number": 63, "lap_number": 3, "date": at(277), "lane_duration": 22.5}],
        "race_control": [],
        "weather": [],
    }
    return tables | changes


def kinds(issues: list[race.Issue]) -> set[str]:
    return {issue.kind for issue in issues}


def test_a_clean_race_has_no_issues() -> None:
    built, issues = race.assemble(one_stopper())
    assert issues == []
    car = built.cars[0]
    assert [lap.compound for lap in car.laps] == ["MEDIUM"] * 3 + ["HARD"] * 3
    assert [lap.age for lap in car.laps] == [0, 1, 2, 2, 3, 4]
    assert [lap.end_ms for lap in car.laps] == [90000, 180000, 275000, 380000, 470000, 560000]
    assert [lap.pit_in for lap in car.laps] == [False, False, True, False, False, False]
    assert (car.laps[2].entry_ms, car.laps[2].exit_ms) == (254500, 277000)


def test_stints_a_lap_early_are_moved_to_the_out_lap() -> None:
    # Melbourne 2026: every stint starts on the in-lap, a lap before the tyres went on.
    built, issues = race.assemble(
        one_stopper(stints=[stint(1, 1, 2, "MEDIUM"), stint(2, 3, 6, "HARD")])
    )
    assert [lap.compound for lap in built.cars[0].laps] == ["MEDIUM"] * 3 + ["HARD"] * 3
    assert kinds(issues) == {"stint moved a lap"}


def test_a_stop_logged_on_the_wrong_lap_is_put_where_its_clock_says() -> None:
    # Melbourne 2026: Norris's lap 11 stop is filed under lap 46.
    pit = [{"driver_number": 63, "lap_number": 46, "date": at(277), "lane_duration": 22.5}]
    built, issues = race.assemble(one_stopper(pit=pit))
    assert built.cars[0].laps[2].entry_ms == 254500
    assert kinds(issues) == {"stop on the wrong lap"}


def test_a_stop_the_pit_table_missed_is_still_a_stop() -> None:
    built, issues = race.assemble(one_stopper(pit=[]))
    assert built.cars[0].laps[2].pit_in
    assert built.cars[0].laps[2].entry_ms is None
    assert kinds(issues) == {"stop missing from the pit table"}


def test_a_drive_through_keeps_its_tyres_and_is_named() -> None:
    built, issues = race.assemble(one_stopper(stints=[stint(1, 1, 6, "MEDIUM")]))
    laps = built.cars[0].laps
    assert [lap.age for lap in laps] == [0, 1, 2, 3, 4, 5]
    assert not laps[2].new_tyres
    assert kinds(issues) == {"stop with no tyre change"}


def test_a_lap_with_no_time_takes_it_from_the_next_laps_start() -> None:
    rows = laps_of(63, [90, 90, 95, 105, 90, 90], out_laps=(4,))
    rows[0]["lap_duration"] = None
    built, issues = race.assemble(one_stopper(laps=rows))
    assert built.cars[0].laps[0].end_ms == 90000
    assert kinds(issues) == {"lap with no time"}


def test_a_lap_with_no_start_takes_it_from_the_lap_before() -> None:
    rows = laps_of(63, [90, 90, 95, 105, 90, 90], out_laps=(4,))
    rows[4]["date_start"] = None
    built, issues = race.assemble(one_stopper(laps=rows))
    assert built.cars[0].laps[4].end_ms == 470000
    assert kinds(issues) == {"lap with no start"}


def test_a_missing_lap_is_filled_from_the_lines_either_side() -> None:
    # Lusail 2026: eight cars have no lap 22 row, yet their lap 23 starts where it ended.
    rows = [r for r in one_stopper()["laps"] if r["lap_number"] != 5]
    built, issues = race.assemble(one_stopper(laps=rows))
    laps = built.cars[0].laps
    assert [lap.number for lap in laps] == [1, 2, 3, 4, 5, 6]
    assert (laps[4].end_ms, laps[4].time_ms, laps[4].compound) == (470000, 90000, "HARD")
    assert kinds(issues) == {"missing lap"}


def test_two_missing_laps_in_a_row_cannot_be_filled() -> None:
    rows = [r for r in one_stopper()["laps"] if r["lap_number"] not in {5, 6}]
    rows.append(laps_of(63, [90, 90, 95, 105, 90, 90, 90])[6])
    built, _ = race.assemble(one_stopper(laps=rows))
    assert [lap.number for lap in built.cars[0].laps] == [1, 2, 3, 4, 7]


def test_one_wrong_line_crossing_is_put_back_where_the_lap_times_say() -> None:
    # Sakhir 2025: Russell's transponder failed and some of his laps start a minute late.
    rows = laps_of(63, [90, 90, 95, 105, 90, 90], out_laps=(4,))
    rows[5]["date_start"] = at(470 + 71)
    built, issues = race.assemble(one_stopper(laps=rows))
    assert built.cars[0].laps[4].end_ms == 470000 + 71000, "the last crossing has no lap after it"
    rows = laps_of(63, [90, 90, 95, 105, 90, 90], out_laps=(4,))
    rows[4]["date_start"] = at(380 + 71)
    built, issues = race.assemble(one_stopper(laps=rows))
    assert [lap.end_ms for lap in built.cars[0].laps][3:] == [380000, 470000, 560000]
    assert built.cars[0].laps[4].time_ms == 90000
    assert kinds(issues) == {"line crossing misfiled"}


def test_an_impossible_lap_time_is_dropped_for_the_clock() -> None:
    rows = laps_of(63, [90, 90, 95, 105, 90, 90], out_laps=(4,))
    rows[1]["lap_duration"] = 31.0
    built, issues = race.assemble(one_stopper(laps=rows))
    assert built.cars[0].laps[1].time_ms == 90000
    assert kinds(issues) == {"lap time against the clock"}


def test_a_car_that_never_ran_a_lap_is_left_out() -> None:
    drivers = [*one_stopper()["drivers"], {"driver_number": 27, "name_acronym": "HUL"}]
    built, _ = race.assemble(one_stopper(drivers=drivers))
    assert [car.number for car in built.cars] == [63]


def rc(seconds: float, category: str, message: str, flag: str | None = None) -> dict[str, Any]:
    return {"date": at(seconds), "category": category, "message": message, "flag": flag}


@pytest.mark.parametrize("deployed", ["SAFETY CAR DEPLOYED", "SAFETY CAR DEPLOYED "])
def test_the_track_goes_green_when_the_field_crosses_the_line_after_in_this_lap(
    deployed: str,
) -> None:
    control = [rc(100, "SafetyCar", deployed), rc(200, "SafetyCar", "SAFETY CAR IN THIS LAP")]
    built, _ = race.assemble(one_stopper(race_control=control))
    assert [(s.t_ms, s.status) for s in built.track] == [
        (0, "green"),
        (100000, "sc"),
        (200000, "sc_ending"),
        (275000, "green"),
    ]


def test_the_pit_lane_is_closed_from_one_message_to_the_next() -> None:
    control = [
        rc(100, "Other", "PIT LANE ENTRY CLOSED"),
        rc(165, "Other", "PIT LANE ENTRY OPEN"),
        rc(300, "Other", "PIT LANE ENTRY CLOSED"),
    ]
    built, _ = race.assemble(one_stopper(race_control=control))
    assert built.pit_closed == [race.Closure(100000, 165000), race.Closure(300000, None)]


@pytest.mark.parametrize("prefix", ["VSC", "VIRTUAL SAFETY CAR"])
def test_a_virtual_safety_car_ends_ten_seconds_after_it_says_so(prefix: str) -> None:
    control = [
        rc(100, "SafetyCar", f"{prefix} DEPLOYED"),
        rc(200, "SafetyCar", f"{prefix} ENDING"),
    ]
    built, _ = race.assemble(one_stopper(race_control=control))
    assert [(s.t_ms, s.status) for s in built.track] == [
        (0, "green"),
        (100000, "vsc"),
        (210000, "green"),
    ]


@pytest.mark.parametrize(
    "stopped",
    [
        rc(100, "Flag", "RED FLAG", "RED"),
        rc(100, "SessionStatus", "SESSION ABORTED"),  # Monza 2026 has no red flag row at all
    ],
)
def test_a_red_flag_lasts_until_the_session_restarts(stopped: dict[str, Any]) -> None:
    control = [
        stopped,
        rc(260, "SessionStatus", "SESSION STARTED"),
    ]
    built, _ = race.assemble(one_stopper(race_control=control))
    assert [(s.t_ms, s.status) for s in built.track] == [
        (0, "green"),
        (100000, "red"),
        (260000, "green"),
    ]


def test_a_safety_car_ends_when_the_leader_crosses_the_line_not_a_lapped_car() -> None:
    backmarker = laps_of(5, [130, 130, 130, 130])
    drivers = [*one_stopper()["drivers"], {"driver_number": 5, "name_acronym": "BOR"}]
    tables = one_stopper(drivers=drivers, laps=one_stopper()["laps"] + backmarker)
    tables["race_control"] = [
        rc(100, "SafetyCar", "SAFETY CAR DEPLOYED"),
        rc(255, "SafetyCar", "SAFETY CAR IN THIS LAP"),
    ]
    built, _ = race.assemble(tables)
    assert built.track[-1] == race.Status(275000, "green")


def test_a_wait_in_the_pit_lane_under_a_red_flag_matches_its_lap() -> None:
    # Zandvoort 2026: the row's clock is the exit, half an hour after the car came in.
    rows = laps_of(63, [90, 90, 95, 1700, 90, 90], out_laps=(4,))
    pit = [{"driver_number": 63, "lap_number": 3, "date": at(1850), "lane_duration": 1580.0}]
    built, issues = race.assemble(one_stopper(laps=rows, pit=pit))
    assert (built.cars[0].laps[2].entry_ms, built.cars[0].laps[2].exit_ms) == (270000, 1850000)
    assert issues == []


def test_a_race_with_no_lap_1_starts_is_refused() -> None:
    # Miami 2025: half the laps are missing and nothing says when lap 1 began.
    rows = laps_of(63, [90, 90, 95, 105, 90, 90])
    rows[0]["date_start"] = None
    with pytest.raises(race.UnusableError, match="lap 1"):
        race.assemble(one_stopper(laps=rows))
