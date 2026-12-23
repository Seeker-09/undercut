"""The parameter file: no hindsight in it, and readable back as it was meant."""

import tomllib
from typing import Any

import pytest
from test_pace import made_up_race

from undercut_fit import params
from undercut_fit.export import rules


def season(count: int = 6) -> list[dict[str, Any]]:
    races = []
    for i in range(1, count + 1):
        race = made_up_race(seed=i)
        race |= {"date": f"2026-0{i}-01", "name": f"Race {i}", "circuit": f"c{i}", "inputs": {}}
        race["result"] = [
            {"number": c["number"], "laps": 57, "status": "Finished"} for c in race["cars"]
        ]
        races.append(race)
    return races


def test_a_race_never_learns_from_itself_or_a_later_one() -> None:
    races = season()
    past = params.before(races, races[3])
    assert [r["id"] for r in past] == ["2026-01", "2026-02", "2026-03"]
    with pytest.raises(ValueError, match="2026-04, 2026-05"):
        params.fit(races[3], races[:5], rules(2026))


def test_changing_the_race_judged_changes_nothing_it_was_fitted_on() -> None:
    races = season()
    before = params.fit(races[5], params.before(races, races[5]), rules(2026))
    for car in races[5]["cars"]:
        for lap in car["laps"]:
            lap["time_ms"] += 9_000
    after = params.fit(races[5], params.before(races, races[5]), rules(2026))
    assert before == after


def test_the_file_reads_back_as_it_was_fitted() -> None:
    races = season()
    fitted = params.fit(races[5], params.before(races, races[5]), rules(2026))
    read = tomllib.loads(params.to_toml(fitted))
    assert read["fitted_through"] == "2026-05-01"
    assert read["pace"]["trend"]["mean"] == pytest.approx(fitted["pace"]["trend"]["mean"], rel=1e-5)
    assert read["pace"]["trend"]["mean"] == pytest.approx(0.05, abs=0.01)
    assert read["rules"]["points"][:3] == [25, 18, 15]


@pytest.mark.parametrize(
    ("value", "text"),
    [(1.0, "1.0"), (0.1234567, "0.123457"), (1e-9, "1e-09"), (True, "true"), ([1, 2], "[1, 2]")],
)
def test_values_are_toml(value: object, text: str) -> None:
    assert params._value(value) == text  # noqa: SLF001
    assert tomllib.loads(f"x = {text}")["x"] == pytest.approx(value, rel=1e-5)
