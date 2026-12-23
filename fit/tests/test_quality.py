"""The data-quality report: what each source got wrong, counted race by race."""

from pathlib import Path
from typing import Any

from test_race import START, one_stopper

from undercut_fit import cache, lane, quality


def official(**changes: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    times = ["1:30.000", "1:30.000", "1:35.000", "1:45.000", "1:30.000", "1:30.000"]
    tables: dict[str, list[dict[str, Any]]] = {
        "results": [{"driverId": "russell", "number": 63, "position": 1, "laps": 6}],
        "laps": [
            {"lap": n, "driverId": "russell", "position": 1, "time": t}
            for n, t in enumerate(times, start=1)
        ],
        "pitstops": [{"driverId": "russell", "lap": 3, "stop": 1, "duration": "22.500"}],
    }
    return tables | changes


RESULT = [{"driver_number": 63, "position": 1}]


def test_sources_that_agree_give_nothing_to_report() -> None:
    assert quality.compare(one_stopper(session_result=RESULT), official()) == {}


def test_a_pit_clock_off_its_line_is_counted() -> None:
    lane_ = lane.Lane("out", in_ms=20_000, out_ms=9_000, pass_ms=4_000)
    found = quality.compare(one_stopper(session_result=RESULT), official(), lane_)
    assert found == {"pit clock off the line": 1}


def test_an_official_stop_openf1_never_saw_is_counted() -> None:
    stops = [*official()["pitstops"], {"driverId": "russell", "lap": 5, "stop": 2}]
    found = quality.compare(one_stopper(session_result=RESULT), official(pitstops=stops))
    assert found == {"official stop OpenF1 lacks": 1}


def test_a_stop_the_officials_lack_is_counted() -> None:
    found = quality.compare(one_stopper(session_result=RESULT), official(pitstops=[]))
    assert found == {"stop the official list lacks": 1}


def test_a_lap_time_the_sources_disagree_on_is_counted() -> None:
    laps = official()["laps"]
    laps[4] = laps[4] | {"time": "1:31.500"}
    found = quality.compare(one_stopper(session_result=RESULT), official(laps=laps))
    assert found == {"lap time the sources disagree on": 1}


def test_a_different_finish_is_counted() -> None:
    found = quality.compare(
        one_stopper(session_result=[{"driver_number": 63, "position": 2}]), official()
    )
    assert found == {"finish the sources disagree on": 1}


def test_lap_times_over_an_hour_are_read() -> None:
    assert quality.lap_ms("1:30.250") == 90250
    assert quality.lap_ms("1:02:03.004") == 3723004


def test_the_report_names_each_race_and_what_was_wrong(tmp_path: Path) -> None:
    store = cache.Store(cache=tmp_path / "cache", manifests=tmp_path / "snapshots")
    raw = one_stopper(session_result=RESULT, pit=[])
    facts = {
        "session_type": "Race",
        "session_name": "Race",
        "circuit_short_name": "Melbourne",
        "date_start": START.isoformat(),
    }
    for table, rows in raw.items():
        store.write("openf1", 2026, "11234", table, rows)
    for table, rows in official().items():
        store.write("jolpica", 2026, "1", table, rows)
    store.write_manifest("openf1", 2026, {"11234": facts | {"tables": {t: {} for t in raw}}})
    store.write_manifest(
        "jolpica", 2026, {"1": {"date": "2026-03-08", "tables": {t: {} for t in official()}}}
    )
    report = quality.report(store, {})
    assert "| 2026 | Melbourne | 1 | 1 stop missing from the pit table |" in report
    assert "1 races" in report
